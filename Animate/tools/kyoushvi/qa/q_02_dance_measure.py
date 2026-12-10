# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-02 dance with arms and phrasing: before/after outcome measurements (ROADMAP-10 Q-02; audit MOTION-05, PRODUCT-04).

Runs inside Blender on the invariants harness's synthetic character (Hero, Rigify human metarig) and optionally on
real harness characters in E:\\Keshii\\Dev\\test-runs (read-only, never saved). Reads only evaluated poses via
qa.metrics.sample / bone_point and bounce's public operators/functions, so the exact same script measures BEFORE
(kyoushvi/main) and AFTER (ky/L-dance) by pointing --root (or Q02_ROOT) at either checkout.

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_02_dance_measure.py \
        -- --root E:/Keshii/Dev/wt/L-dance --out q02_after.json [--harness]
"""
import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

THIS_ROOT = Path(__file__).resolve().parents[3]


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Measure Q-02 Dance metrics")
    parser.add_argument("--root", default=os.environ.get("Q02_ROOT", str(THIS_ROOT)),
                        help="Checkout root whose setup_wizard add-on is loaded")
    parser.add_argument("--out", default=None, help="Optional JSON output path")
    parser.add_argument("--harness", action="store_true",
                        help="Also measure real characters in E:/Keshii/Dev/test-runs (read-only)")
    parser.add_argument("--quick", action="store_true", help="Skip 24/60 fps extras for faster iteration")
    return parser.parse_args(argv)


def _boot(root):
    """Enable setup_wizard from `root` (may differ from THIS_ROOT when measuring BEFORE on main)."""
    root = Path(root).resolve()
    for entry in (str(root), str(THIS_ROOT / "tools" / "kyoushvi")):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="q02_cfg_"))
    if "setup_wizard" in sys.modules:
        addon_utils.disable("setup_wizard", default_set=False)
        for mod in [m for m in list(sys.modules) if m == "setup_wizard" or m.startswith("setup_wizard.")]:
            del sys.modules[mod]

    def reraise(error):
        raise error

    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    actual = Path(setup_wizard.__file__).resolve().parents[1]
    if actual != root:
        raise RuntimeError("Loaded setup_wizard from %s, wanted %s" % (actual, root))
    return root


def accented_song(path, bpm=120.0, first=0.25, seconds=12.0, downbeat_index=0, accent_gain=2.0, rate=44100):
    """Synthetic 4/4 WAV with kicks on every beat and a louder downbeat kick every 4th beat at `downbeat_index`."""
    rng = np.random.default_rng(7)
    audio = rng.normal(0.0, 0.005, int(seconds * rate))
    kick_t = np.arange(int(0.15 * rate)) / rate
    kick = np.sin(2.0 * np.pi * (55.0 + 90.0 * np.exp(-kick_t * 40.0)) * kick_t) * np.exp(-kick_t * 18.0)
    beat_sec = 60.0 / bpm
    index = 0
    t = first
    while t < seconds - 0.2:
        i = int(t * rate)
        gain = accent_gain if (index % 4) == (downbeat_index % 4) else 1.0
        n = min(len(kick), len(audio) - i)
        if n > 0:
            audio[i:i + n] += kick[:n] * gain
        t += beat_sec
        index += 1
    audio = audio / max(float(np.abs(audio).max()), 1e-6) * 0.85
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes((audio * 32767).astype("<i2").tobytes())
    return path


def _arm_bone_pair(rig, side):
    pb = rig.pose.bones
    sh = "DEF-upper_arm." + side if "DEF-upper_arm." + side in pb else "ORG-upper_arm." + side
    hd = "DEF-hand." + side if "DEF-hand." + side in pb else "ORG-hand." + side
    return sh, hd


def _sample_rig_points(scene, rig, frames, names, muted=False):
    """Sample world positions of `names` on `frames` via qa.metrics.sample/bone_point, optionally muting bounce.
    When muting, any unkeyed arm/body control left off-rest by the layer is temporarily reset so `still` reflects
    the true pre-dance pose (just as Clear Dance does)."""
    from qa import metrics
    from setup_wizard.kyoushvi import anim_utils, bounce
    track = rig.animation_data.nla_tracks.get(bounce.TRACK) if rig.animation_data else None
    was = track.mute if track is not None else None
    saved = []
    if muted:
        keyed = {c.data_path for c in anim_utils.action_fcurves(rig) if len(c.keyframe_points)}
        arm_ctrls = [n + "." + s for s in ("L", "R")
                     for n in ("hand_ik", "upper_arm_ik_target", "upper_arm_fk", "forearm_fk")]
        for cname in list(bounce.CONTROLS) + arm_ctrls:
            bone = rig.pose.bones.get(cname)
            if bone is None:
                continue
            saved.append((bone, bone.location.copy(), bone.rotation_quaternion.copy(), bone.rotation_euler.copy()))
            if bone.path_from_id("location") not in keyed:
                bone.location = (0.0, 0.0, 0.0)
            rot_prop = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
                bone.rotation_mode, "rotation_euler")
            if bone.path_from_id(rot_prop) not in keyed:
                bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                bone.rotation_euler = (0.0, 0.0, 0.0)
    if track is not None:
        track.mute = muted
    try:
        readers = {name: metrics.bone_point(rig, name, "head") for name in names}
        rows = metrics.sample(scene, frames, lambda f: {n: Vector(r(f)) for n, r in readers.items()})
    finally:
        if track is not None:
            track.mute = was
        for bone, loc, quat, eul in saved:
            bone.location, bone.rotation_quaternion, bone.rotation_euler = loc, quat, eul
    return rows


def measure_arms(scene, rig, frames):
    """Hand-to-shoulder distance change (mm), arm hang angle from vertical (deg), and lagged hand sway (mm)."""
    pairs = {s: _arm_bone_pair(rig, s) for s in ("L", "R")}
    names = sorted({n for pair in pairs.values() for n in pair})
    still = _sample_rig_points(scene, rig, frames, names, muted=True)
    danced = _sample_rig_points(scene, rig, frames, names, muted=False)
    max_dist_change = 0.0
    max_lag = 0.0
    angles_before, angles_after = [], []
    down = Vector((0.0, 0.0, -1.0))
    for i in range(len(frames)):
        for side in ("L", "R"):
            sh_n, hd_n = pairs[side]
            v0 = still[i][hd_n] - still[i][sh_n]
            v1 = danced[i][hd_n] - danced[i][sh_n]
            max_dist_change = max(max_dist_change, abs(v1.length - v0.length))
            if i == len(frames) // 2:
                if v0.length > 1e-6:
                    angles_before.append(math.degrees(v0.angle(down)))
                if v1.length > 1e-6:
                    angles_after.append(math.degrees(v1.angle(down)))
            # Relative horizontal displacement between wrist and shoulder (removing constant drop offset)
    # Compute hand world motion and hand-vs-shoulder lag across frames (removing constant drop offset)
    hand_world_move = 0.0
    for side in ("L", "R"):
        sh_n, hd_n = pairs[side]
        danced_hd = [danced[i][hd_n] for i in range(len(frames))]
        mean_hd = sum(danced_hd, Vector((0.0, 0.0, 0.0))) / max(len(danced_hd), 1)
        still_hd = [still[i][hd_n] for i in range(len(frames))]
        mean_still_hd = sum(still_hd, Vector((0.0, 0.0, 0.0))) / max(len(still_hd), 1)
        for i in range(len(frames)):
            hand_world_move = max(hand_world_move, ((danced_hd[i] - mean_hd) - (still_hd[i] - mean_still_hd)).length)
        rels = [danced[i][hd_n] - danced[i][sh_n] for i in range(len(frames))]
        mean_rel = sum(rels, Vector((0.0, 0.0, 0.0))) / max(len(rels), 1)
        still_rels = [still[i][hd_n] - still[i][sh_n] for i in range(len(frames))]
        mean_still = sum(still_rels, Vector((0.0, 0.0, 0.0))) / max(len(still_rels), 1)
        for i in range(len(frames)):
            delta = (rels[i] - mean_rel) - (still_rels[i] - mean_still)
            max_lag = max(max_lag, delta.length)
    return {
        "max_dist_change_mm": round(max_dist_change * 1000.0, 3),
        "arm_angle_before_deg": round(sum(angles_before) / max(len(angles_before), 1), 2),
        "arm_angle_after_deg": round(sum(angles_after) / max(len(angles_after), 1), 2),
        "hand_world_move_mm": round(hand_world_move * 1000.0, 3),
        "hand_sway_mm": round(max_lag * 1000.0, 3),
    }


def measure_dips(scene, rig, beat, period, start_frame, end_frame, sub=10):
    """Dip timing error (frames) and per-beat dip depths (mm) for all interior beats in [start_frame, end_frame]."""
    k_start = math.ceil((start_frame - beat) / period)
    k_end = math.floor((end_frame - beat) / period)
    beats = [(k, beat + k * period) for k in range(k_start, k_end + 1)
             if start_frame + 0.4 * period <= beat + k * period <= end_frame - 0.4 * period]
    if not beats:
        return {"beats": 0, "max_err_frames": 999.0, "depths_mm": []}
    lo = int(math.floor((beats[0][1] - 0.45 * period) * sub))
    hi = int(math.ceil((beats[-1][1] + 0.45 * period) * sub))
    subframes = [i / sub for i in range(lo, hi + 1)]
    still_z = [row["torso"].z for row in _sample_rig_points(scene, rig, [b for _k, b in beats], ("torso",), muted=True)]
    zs = [row["torso"].z for row in _sample_rig_points(scene, rig, subframes, ("torso",), muted=False)]
    rows = list(zip(subframes, zs))
    errors = []
    depths = []
    for (k, b), z0 in zip(beats, still_z):
        part = [r for r in rows if b - 0.4 * period <= r[0] <= b + 0.4 * period]
        low_f, low_z = min(part, key=lambda r: r[1])
        errors.append(float(abs(low_f - b)))
        depths.append((k, round(float((z0 - low_z) * 1000.0), 3)))
    return {
        "beats": len(beats),
        "max_err_frames": round(float(max(errors)), 3),
        "depths_mm": depths,
    }


def measure_bars(scene, rig, beat, period, start_frame, end_frame, samples_per_beat=4):
    """Compare all complete 4-beat bars inside [start_frame, end_frame]: min pairwise & consecutive difference (mm)."""
    from qa import metrics
    names = [n for n in ("torso", "head", "DEF-hand.L", "DEF-hand.R") if n in rig.pose.bones]
    bar_len = 4.0 * period
    first_bar = math.ceil((start_frame - beat) / bar_len)
    last_bar = math.floor((end_frame - beat) / bar_len) - 1
    bars = []
    inv_world = rig.matrix_world.inverted()
    readers = {n: metrics.bone_point(rig, n, "head") for n in names}
    for bar_idx in range(first_bar, last_bar + 1):
        b0 = beat + bar_idx * bar_len
        frames = [b0 + (s / samples_per_beat) * period for s in range(4 * samples_per_beat)]
        sampled = metrics.sample(scene, frames, lambda f: [inv_world @ Vector(readers[n](f)) for n in names])
        bars.append((bar_idx, sampled))
    if len(bars) < 2:
        return {"bars": len(bars), "min_pair_diff_mm": 0.0, "min_consec_diff_mm": 0.0}

    def bar_diff(a, b):
        return max((pa - pb).length for fa, fb in zip(a, b) for pa, pb in zip(fa, fb)) * 1000.0

    pairs = [bar_diff(bars[i][1], bars[j][1]) for i in range(len(bars)) for j in range(i + 1, len(bars))]
    consec = [bar_diff(bars[i][1], bars[i + 1][1]) for i in range(len(bars) - 1)]
    return {
        "bars": len(bars),
        "min_pair_diff_mm": round(min(pairs), 3),
        "min_consec_diff_mm": round(min(consec), 3),
    }


def measure_blend(scene, rig, start, end, blend_in_s, blend_out_s):
    """Torso bounce amplitude (mm) at start, end, and midpoint of blend_in/blend_out."""
    fps = scene.render.fps / scene.render.fps_base
    mid_frame = int(round(0.5 * (start + end)))
    in_mid = start + 0.5 * blend_in_s * fps
    out_mid = end - 0.5 * blend_out_s * fps
    probe = [float(start), float(end), in_mid, out_mid, float(mid_frame)]
    still = [row["torso"] for row in _sample_rig_points(scene, rig, probe, ("torso",), muted=True)]
    moved = [row["torso"] for row in _sample_rig_points(scene, rig, probe, ("torso",), muted=False)]
    diffs = [(m - s).length * 1000.0 for m, s in zip(moved, still)]
    return {
        "start_mm": round(diffs[0], 3),
        "end_mm": round(diffs[1], 3),
        "blend_in_mid_mm": round(diffs[2], 3),
        "blend_out_mid_mm": round(diffs[3], 3),
        "middle_mm": round(diffs[4], 3),
    }


def _open_hero(work, fps=30, seeded=False, seconds=12.0):
    from qa import invariants
    ctx = invariants.open_file(invariants.base_file(work, fps, seeded=seeded))
    scene = ctx.scene
    scene.frame_start = 1
    scene.frame_end = int(round(seconds * fps))
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 120.0
    scene.ky_bounce_style = "GROOVE"
    scene.ky_bounce_strength = 1.0
    scene.ky_bounce_half = False
    scene.ky_bounce_flip = False
    scene.ky_chest_bounce = True
    invariants._hide_meshes(ctx)
    return ctx


def _set_ik_stretch(rig, value):
    for side in ("L", "R"):
        sw = rig.pose.bones.get("upper_arm_parent." + side)
        if sw is not None and "IK_Stretch" in sw:
            sw["IK_Stretch"] = float(value)


def _pose_arms_out(rig):
    """Pose IK hands inward and forward (bent elbows, ~75% reach so IK_Stretch=0 is not locked straight) on frame 1."""
    pb = rig.pose.bones
    for side in ("L", "R"):
        hand = pb["hand_ik." + side]
        sh = pb["ORG-upper_arm." + side].head
        hd = pb["ORG-hand." + side].head
        # Bring wrist 30% closer to shoulder and slightly forward (-Y in rig space) so elbows bend cleanly
        target = sh + (hd - sh) * 0.70 + Vector((0.0, -0.10, -0.05))
        delta_rig = target - hd
        m0 = rig.convert_space(
            pose_bone=hand, matrix=Matrix.Identity(4), from_space="LOCAL", to_space="POSE").translation
        axes = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        cols = [rig.convert_space(
            pose_bone=hand, matrix=Matrix.Translation(a), from_space="LOCAL", to_space="POSE").translation - m0
            for a in axes]
        space_inv = Matrix(cols).transposed().inverted_safe()
        hand.location = space_inv @ delta_rig
        hand.keyframe_insert("location", frame=1)
        if hand.rotation_mode == "QUATERNION":
            hand.rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.radians(15.0 if side == "L" else -15.0))
            hand.keyframe_insert("rotation_quaternion", frame=1)
        else:
            hand.rotation_euler = Euler((0.0, 0.0, math.radians(15.0 if side == "L" else -15.0)), hand.rotation_mode)
            hand.keyframe_insert("rotation_euler", frame=1)


def _layer_hash(rig):
    from setup_wizard.kyoushvi import bounce, keyops
    strip = bounce.bounce_strip(rig)
    digest = hashlib.sha1()
    for layer in strip.action.layers:
        for action_strip in layer.strips:
            for bag in action_strip.channelbags:
                for curve in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index)):
                    digest.update(keyops.curve_fingerprint(curve).encode())
    return digest.hexdigest()


def measure_synthetic(work, quick=False):
    from qa import invariants
    from setup_wizard.kyoushvi import bounce, reference, song

    invariants.build_characters(work)
    out = {}

    # 1. Q-02a Song slot priority + accented downbeat
    ctx = _open_hero(work, fps=30, seeded=False, seconds=12.0)
    scene, hero = ctx.scene, ctx.hero
    vocal_wav = accented_song(work / "vocal_95.wav", bpm=95.0, first=0.1, seconds=12.0, accent_gain=1.0)
    ref_wav = accented_song(work / "ref_105.wav", bpm=105.0, first=0.1, seconds=12.0, accent_gain=1.0)
    song_wav = accented_song(work / "song_120_db2.wav", bpm=120.0, first=0.25, seconds=12.0,
                             downbeat_index=2, accent_gain=2.0)
    editor = scene.sequence_editor_create()
    vocal = editor.strips.new_sound("vocal", str(vocal_wav), 1, 1)
    scene["_ky_lipsync_strips"] = json.dumps([vocal.name])
    editor.strips.new_sound(reference.SOUND_STRIP, str(ref_wav), 2, 1)
    bpy.ops.kyoushvi.add_song(filepath=str(song_wav))
    slot = song.strip(scene)
    scene.ky_bounce_follow = True
    chosen = bounce.sound_strip(scene)
    period, beat, bpm, source = bounce.beat_grid(scene)
    expected_db = 1.0 + (0.25 + 2.0 * 0.5) * 30.0   # downbeat at beat index 2 (1.25 s)
    bar_period = 4.0 * period
    db_err = min(abs((beat - expected_db) % bar_period), bar_period - abs((beat - expected_db) % bar_period))
    out["song_slot"] = {
        "picked_song_slot": chosen == slot,
        "picked_name": chosen.name if chosen else "",
        "bpm": round(bpm, 2),
        "source": source,
        "downbeat_err_frames": round(db_err, 3),
    }

    # Make Dance on accented song -> measure dips, downbeat accent, bars, blend
    t0 = time.perf_counter()
    ok, _ = invariants.press("kyoushvi.make_bounce")
    make_s = time.perf_counter() - t0
    blend_in_s = float(getattr(scene, "ky_bounce_blend_in", 0.0))
    blend_out_s = float(getattr(scene, "ky_bounce_blend_out", 0.0))
    fps = 30.0
    in_start = scene.frame_start + blend_in_s * fps + 2.0
    in_end = scene.frame_end - blend_out_s * fps - 2.0
    dips = measure_dips(scene, hero, beat, period, in_start, in_end)
    db_depths = [d for k, d in dips["depths_mm"] if (k % 4) == 0]
    off_depths = [d for k, d in dips["depths_mm"] if (k % 4) in (1, 3)]
    db_ratio = ((sum(db_depths) / len(db_depths)) / max(sum(off_depths) / len(off_depths), 1e-6)
                if (db_depths and off_depths) else 1.0)
    bars = measure_bars(scene, hero, beat, period, in_start, in_end)
    blend = measure_blend(scene, hero, scene.frame_start, scene.frame_end,
                          blend_in_s or 0.5, blend_out_s or 0.5)
    h1 = _layer_hash(hero)
    invariants.press("kyoushvi.make_bounce")
    h2 = _layer_hash(hero)
    scene.ky_bounce_half = True
    invariants.press("kyoushvi.make_bounce")
    bars_half = measure_bars(scene, hero, beat, period, in_start, in_end)
    scene.ky_bounce_half = False
    out["phrasing_30fps"] = {
        "ok": ok,
        "make_seconds_12s": round(make_s, 3),
        "deterministic": h1 == h2,
        "max_dip_err_frames": dips["max_err_frames"],
        "beats_checked": dips["beats"],
        "downbeat_ratio": round(db_ratio, 3),
        "downbeat_mean_mm": round(sum(db_depths) / max(len(db_depths), 1), 2),
        "offbeat_mean_mm": round(sum(off_depths) / max(len(off_depths), 1), 2),
        "bars": bars,
        "bars_half": bars_half,
        "blend": blend,
    }

    # 2. Q-02b Arms: unposed / posed, IK_Stretch 1 & 0, Strength 0.5 / 1 / 2, 24/30/60 fps
    arm_cases = {}
    fps_list = (30,) if quick else (24, 30, 60)
    for fps_val in fps_list:
        for stretch in (1.0, 0.0):
            ctx = _open_hero(work, fps=fps_val, seeded=False, seconds=6.0)
            scene, hero = ctx.scene, ctx.hero
            _set_ik_stretch(hero, stretch)
            invariants.press("kyoushvi.make_bounce")
            frames = list(range(scene.frame_start, scene.frame_end + 1))
            key = "unposed_fps%d_stretch%d" % (fps_val, int(stretch))
            arm_cases[key] = measure_arms(scene, hero, frames)
            if fps_val == 30 and stretch == 0.0:
                for strength in (0.5, 2.0):
                    scene.ky_bounce_strength = strength
                    arm_cases["unposed_fps30_stretch0_str%.1f" % strength] = measure_arms(scene, hero, frames)
        # Posed IK arms
        ctx = _open_hero(work, fps=fps_val, seeded=False, seconds=6.0)
        scene, hero = ctx.scene, ctx.hero
        _set_ik_stretch(hero, 0.0)
        _pose_arms_out(hero)
        invariants.press("kyoushvi.make_bounce")
        frames = list(range(scene.frame_start, scene.frame_end + 1))
        arm_cases["posed_fps%d_stretch0" % fps_val] = measure_arms(scene, hero, frames)
        if fps_val == 30:
            scene.ky_bounce_strength = 2.0
            arm_cases["posed_fps30_stretch0_str2.0"] = measure_arms(scene, hero, frames)
    # Seeded Hero (all controls keyed, Euler chest)
    ctx = _open_hero(work, fps=30, seeded=True, seconds=6.0)
    scene, hero = ctx.scene, ctx.hero
    invariants.press("kyoushvi.make_bounce")
    arm_cases["seeded_fps30"] = measure_arms(scene, hero, list(range(scene.frame_start, scene.frame_end + 1)))
    out["arms"] = arm_cases
    return out


HARNESS_CHARS = [
    ("Changli", Path(r"E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend")),
    ("Yvonne", Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Yvonne_result.blend")),
    ("Nanally", Path(r"E:\Keshii\Dev\test-runs\NEVERNESS_TO_EVERNESS\Nanally_result.blend")),
]


def measure_harness():
    from setup_wizard.kyoushvi import bounce, character
    out = {}
    for label, path in HARNESS_CHARS:
        if not path.is_file():
            out[label] = {"skipped": "file not found: %s" % path}
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and "torso" in o.pose.bones), None)
        if rig is None:
            out[label] = {"skipped": "no torso rig"}
            continue
        character.pick(bpy.context, rig)
        fps = scene.render.fps / scene.render.fps_base
        scene.frame_start = 1
        scene.frame_end = int(round(12.0 * fps))
        scene.ky_bounce_follow = False
        scene.ky_bounce_bpm = 120.0
        scene.ky_bounce_style = "GROOVE"
        scene.ky_bounce_strength = 1.0
        scene.ky_bounce_half = False
        scene.ky_bounce_flip = False
        scene.ky_chest_bounce = True
        for obj in bpy.data.objects:
            if obj.type == "MESH":
                obj.hide_viewport = True
        t0 = time.perf_counter()
        res = bpy.ops.kyoushvi.make_bounce()
        make_s = time.perf_counter() - t0
        period, beat, _bpm, _src = bounce.beat_grid(scene)
        blend_in_s = float(getattr(scene, "ky_bounce_blend_in", 0.0))
        blend_out_s = float(getattr(scene, "ky_bounce_blend_out", 0.0))
        in_start = scene.frame_start + blend_in_s * fps + 2.0
        in_end = scene.frame_end - blend_out_s * fps - 2.0
        # Sample every frame up to 6 s for arm distance, full 12 s for bars & dips
        step_f = 1 if fps <= 30 else 2
        arm_frames = list(range(scene.frame_start, min(scene.frame_end, int(round(6.0 * fps))) + 1, step_f))
        arms = measure_arms(scene, rig, arm_frames)
        dips = measure_dips(scene, rig, beat, period, in_start, in_end, sub=4)
        bars = measure_bars(scene, rig, beat, period, in_start, in_end, samples_per_beat=4)
        # Also test posed IK arms on real character
        bpy.ops.kyoushvi.clear_bounce()
        _pose_arms_out(rig)
        bpy.ops.kyoushvi.make_bounce()
        arms_posed = measure_arms(scene, rig, arm_frames)
        out[label] = {
            "rig": rig.name,
            "fps": round(fps, 2),
            "ok": res == {"FINISHED"},
            "make_seconds_12s": round(make_s, 3),
            "arms_unposed": arms,
            "arms_posed": arms_posed,
            "max_dip_err_frames": dips["max_err_frames"],
            "bars": bars,
        }
    return out


def main():
    args = _parse_args()
    root = _boot(args.root)
    work = Path(tempfile.mkdtemp(prefix="q02_meas_"))
    report = {
        "root": str(root),
        "synthetic": measure_synthetic(work, quick=args.quick),
    }
    if args.harness:
        report["harness"] = measure_harness()
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text, flush=True)


if __name__ == "__main__":
    main()
