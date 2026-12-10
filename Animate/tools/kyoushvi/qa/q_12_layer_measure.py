# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-12 spring as an additive layer: the numbers its acceptance check is made of (ROADMAP-10 Q-12; audit SECONDARY-08).
Runs inside Blender on the synthetic character of q_10_spring_measure (the harness's Hero with more strands). It only
presses the real buttons and reads the evaluated pose, the rig's curves and the invariants snapshot, so the same code
measures the add-on before Q-12 (the spring keyed into the rig's own action) and after it (a layer).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_12_layer_measure.py \\
        -- --out q12.json

Scenarios (each opens the character fresh):
    flip      a hair flip keyed by hand at frames 20-30 on the root of the 33 cm strand, then Make Spring, then Make
              Walk (Hair & cloth bakes again by itself): are the user's hair keys bit for bit what they were, how far
              (degrees) the hair at the flip's peak is from the flip, how much the spring adds on top
    breeze    Make Sway on the sprung hair: the largest gap between what shows and spring ⊗ sway, |q| - 1
    clear     Make Spring then Clear Spring: every difference the invariants snapshot finds against before
    legacy    the spring keyed into the rig's own action by the bake before Q-12 (bake_spring, ledger feature
              "spring"), then Make Spring and Clear Spring: differences against before that bake
    preledger spring keys written straight into the action with only the results record naming their frames (a file
              from before S1-20): Clear Spring leaves no key in those frames and every key outside them
measure_all(work) -> {scenario: numbers}.
"""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

from mathutils import Quaternion

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT, ROOT / "tools" / "kyoushvi"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from qa import invariants  # noqa: E402
from qa import q_10_spring_measure as q10  # noqa: E402

FPS = 30
FLIP_BONE = "hair.001"
FLIP = {20: 0.0, 25: 70.0, 30: 0.0}   # frame: degrees about the bone's own X axis
HAIR = q10.all_strands()


def _hair_bones(rig):
    return [name for prefix in HAIR for name in q10.strand_bones(prefix) if name in rig.pose.bones]


def _rotation_paths(rig, names):
    return {rig.pose.bones[name].path_from_id(prop) for name in names
            for prop in ("rotation_quaternion", "rotation_euler", "rotation_axis_angle")}


def _fingerprint(rig, paths):
    from setup_wizard.kyoushvi import keyops
    return keyops.fingerprint(rig, paths=paths)


def _key_flip(rig):
    bone = rig.pose.bones[FLIP_BONE]
    bone.rotation_mode = "QUATERNION"
    for frame, degrees in sorted(FLIP.items()):
        bone.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(degrees))
        bone.keyframe_insert("rotation_quaternion", frame=frame, group=FLIP_BONE)
    # a second hand key on a lower bone, so more than one curve set has the user's keys
    lower = rig.pose.bones["hair.002"]
    lower.rotation_mode = "QUATERNION"
    for frame in (1, 60):
        lower.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(10.0))
        lower.keyframe_insert("rotation_quaternion", frame=frame, group="hair.002")


def _shown(scene, rig, name, frame):
    scene.frame_set(frame)
    return rig.pose.bones[name].matrix_basis.to_quaternion()


def _angle(a, b):
    return math.degrees(a.rotation_difference(b).angle)


def _open():
    ctx = q10.open_scene(WORK, FPS)
    ctx.scene.ky_motion_target = "HAIR"
    ctx.scene.ky_spring_collide = False
    return ctx


def flip():
    ctx = _open()
    scene, rig = ctx.scene, ctx.hero
    _key_flip(rig)
    names = _hair_bones(rig)
    paths = _rotation_paths(rig, names)
    before = _fingerprint(rig, paths)
    ok, text = invariants.press("kyoushvi.bake_spring")
    if not ok:
        raise RuntimeError(text)
    after_spring = _fingerprint(rig, paths)
    peak = max(FLIP, key=FLIP.get)
    target = Quaternion((1.0, 0.0, 0.0), math.radians(FLIP[peak]))
    flip_after_spring = _angle(_shown(scene, rig, FLIP_BONE, peak), target)
    scene.ky_walk_mode = "IN_PLACE"
    scene.frame_set(scene.frame_start)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError(text)
    after_walk = _fingerprint(rig, paths)
    flip_after_walk = _angle(_shown(scene, rig, FLIP_BONE, peak), target)
    # the flip shows: the largest turn of its bone away from rest around the flip's frames (a spring lags a fast flip,
    # so its peak may come a few frames late; without the flip the bone only wobbles a few degrees)
    lo, hi = min(FLIP) - 2, max(FLIP) + 10
    flip_peak = max(_angle(_shown(scene, rig, FLIP_BONE, f), Quaternion()) for f in range(lo, hi + 1))
    # the spring on top: the tip bone's largest turn away from its own (unkeyed) pose over the walk
    tip = q10.strand_bones("hair")[-1]
    rest = Quaternion()
    on_top = max(_angle(_shown(scene, rig, tip, f), rest) for f in range(scene.frame_start, scene.frame_end + 1, 2))
    return {"user_keys_same_after_spring": before == after_spring, "user_keys_same_after_walk": before == after_walk,
            "flip_error_deg_after_spring": flip_after_spring, "flip_error_deg_after_walk": flip_after_walk,
            "flip_peak_deg_after_walk": flip_peak,
            "spring_on_top_deg": on_top, "flip_deg": FLIP[peak]}


def _sway_rotations(rig, name, frames):
    """What the sway driver or the layer adds, from the add-on's own record of the wave (after Q-12), else None."""
    bone = rig.pose.bones[name]
    wave = bone.get("ky_sway_wave")
    if wave is None:
        return None
    amplitude, omega, phase = (float(v) for v in wave)
    return [Quaternion((1.0, amplitude * math.sin(f / FPS * omega - phase), 0.0, 0.0)).normalized() for f in frames]


def breeze():
    ctx = _open()
    scene, rig = ctx.scene, ctx.hero
    _key_flip(rig)
    ok, text = invariants.press("kyoushvi.bake_spring")
    if not ok:
        raise RuntimeError(text)
    names = q10.strand_bones("hair")
    frames = list(range(scene.frame_start, scene.frame_end + 1, 3))
    sprung = {name: [_shown(scene, rig, name, f) for f in frames] for name in names}
    ok, text = invariants.press("kyoushvi.add_sway")
    if not ok:
        return {"error": "Make Sway refused on sprung hair: %s" % text}
    worst, norm = 0.0, 0.0
    for name in names:
        waves = _sway_rotations(rig, name, frames)
        if waves is None:
            return {"error": "no wave recorded on %s" % name}
        for frame, base, wave in zip(frames, sprung[name], waves):
            scene.frame_set(frame)
            pose_bone = rig.pose.bones[name]
            q = Quaternion(pose_bone.rotation_quaternion) if pose_bone.rotation_mode == "QUATERNION" \
                else pose_bone.matrix_basis.to_quaternion()
            norm = max(norm, abs(q.magnitude - 1.0))
            worst = max(worst, _angle(q.normalized(), base @ wave))
    sway_deg = max(math.degrees(2.0 * math.atan(float(rig.pose.bones[n]["ky_sway_wave"][0]))) for n in names)
    return {"composed_error_deg": worst, "unit_error": norm, "sway_amplitude_deg": sway_deg}


def _differences(ctx, before):
    changes, _owned = invariants.compare(ctx, before, invariants.snapshot(ctx))
    return {domain: items[:4] for domain, items in changes.items() if items}


def clear():
    ctx = _open()
    _key_flip(ctx.hero)
    ctx.scene.frame_set(1)
    before = invariants.snapshot(ctx)
    for idname in ("kyoushvi.bake_spring", "kyoushvi.clear_spring"):
        ok, text = invariants.press(idname)
        if not ok:
            raise RuntimeError(text)
    ctx.scene.frame_set(1)
    diff = _differences(ctx, before)
    return {"differences": diff, "count": sum(len(v) for v in diff.values())}


def legacy():
    ctx = _open()
    scene, rig = ctx.scene, ctx.hero
    _key_flip(rig)
    scene.frame_set(1)
    before = invariants.snapshot(ctx)
    from setup_wizard.kyoushvi import sway_spring
    # the spring as Make Spring keyed it before Q-12: into the rig's own action, owned by the ledger feature "spring"
    sway_spring.bake_spring(rig, scene, "HAIR", scene.frame_start, scene.frame_end,
                            *sway_spring.PRESETS[scene.ky_spring_preset_hair])
    from setup_wizard.kyoushvi import results
    results.remember(rig, results.SPRING, {"HAIR": {"settings": {"preset": scene.ky_spring_preset_hair,
                                                                 "collide": False},
                                                    "start": scene.frame_start, "end": scene.frame_end}})
    for idname in ("kyoushvi.bake_spring", "kyoushvi.clear_spring"):
        ok, text = invariants.press(idname)
        if not ok:
            raise RuntimeError(text)
    scene.frame_set(1)
    diff = _differences(ctx, before)
    return {"differences": diff, "count": sum(len(v) for v in diff.values())}


def preledger():
    ctx = _open()
    rig = ctx.hero
    names = q10.strand_bones("hair")
    start, end = 10, 40
    outside = {}
    for name in names:
        bone = rig.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        for frame in (5, 50):   # the user's keys outside the spring's frames
            bone.rotation_quaternion = Quaternion((0.0, 1.0, 0.0), math.radians(5.0))
            bone.keyframe_insert("rotation_quaternion", frame=frame)
        for frame in range(start, end + 1):   # the old bake's keys: every frame, no ledger
            bone.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(3.0 * math.sin(frame / 3.0)))
            bone.keyframe_insert("rotation_quaternion", frame=frame)
        outside[name] = 2
    from setup_wizard.kyoushvi import keyops, results
    results.remember(rig, results.SPRING, {"HAIR": {"settings": {"preset": "CALM", "collide": False},
                                                    "start": start, "end": end}})
    ok, text = invariants.press("kyoushvi.clear_spring")
    if not ok:
        raise RuntimeError(text)
    inside_left, outside_left = 0, 0
    for name in names:
        path = rig.pose.bones[name].path_from_id("rotation_quaternion")
        for index in range(4):
            curve = keyops.find_fcurve(rig, path, index)
            frames = [k.co.x for k in curve.keyframe_points] if curve is not None else []
            inside_left += sum(1 for f in frames if start - 0.5 <= f <= end + 0.5)
            outside_left += sum(1 for f in frames if not start - 0.5 <= f <= end + 0.5)
    return {"keys_left_inside": inside_left, "keys_left_outside": outside_left,
            "keys_outside_before": sum(outside.values()) * 4}


SCENARIOS = ("flip", "breeze", "clear", "legacy", "preledger")
WORK = None


def measure_all(work, only=SCENARIOS):
    global WORK
    WORK = Path(work)
    out = {}
    for name in only:
        try:
            out[name] = globals()[name]()
        except Exception as error:  # noqa: BLE001 - a scenario that cannot run is a number too ("error")
            import traceback
            traceback.print_exc()
            out[name] = {"error": "%s: %s" % (type(error).__name__, error)}
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="q_12_layer_measure")
    parser.add_argument("--out", default="")
    parser.add_argument("--only", default=",".join(SCENARIOS))
    args = parser.parse_args(argv)
    invariants.enable_addon()
    numbers = q10._json_safe(measure_all(tempfile.mkdtemp(prefix="q12_"), tuple(args.only.split(","))))
    text = json.dumps(numbers, indent=1, sort_keys=True, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print("Q12 NUMBERS " + json.dumps(numbers, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
