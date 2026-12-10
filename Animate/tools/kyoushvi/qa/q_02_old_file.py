# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-02: a dance made before Q-02 (by another checkout, e.g. an export of kyoushvi/main) opened with this one.

Makes a Dance on the invariants harness's Hero with the OLD add-on, saves the file, switches the add-on to THIS
checkout in the same Blender, opens the file and reports what a user would see: whether Update lights up without a
change (results.changed), whether Strength still works, and whether Clear and Update + Clear give the rig back
exactly (invariants.snapshot / compare without a policy, plus the evaluated pose of the body and the arms).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_02_old_file.py \
        -- --old-root <checkout or export of kyoushvi/main> [--out result.json]

Exit code 1 when one of the expectations fails.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import bpy

THIS_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(THIS_ROOT / "tools" / "kyoushvi"))

from qa import invariants  # noqa: E402
from qa import q_02_dance_measure as measure  # noqa: E402

PROBE = ("torso", "chest", "head", "hand_ik.L", "hand_ik.R", "DEF-hand.L", "DEF-hand.R", "DEF-forearm.L")


def _args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--old-root", required=True, help="checkout whose setup_wizard makes the old dance")
    parser.add_argument("--out", default=None)
    parser.add_argument("--fps", type=int, nargs="*", default=[24, 30, 60])
    return parser.parse_args(argv)


def _pose(scene, rig, frames):
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append([rig.pose.bones[name].matrix.copy() for name in PROBE if name in rig.pose.bones])
    return out


def _pose_diff(a, b):
    worst = 0.0
    for row_a, row_b in zip(a, b):
        for ma, mb in zip(row_a, row_b):
            worst = max(worst, (ma.translation - mb.translation).length,
                        ma.to_quaternion().rotation_difference(mb.to_quaternion()).angle)
    return worst


def _changes(ctx, before, after):
    changes, _owned = invariants.compare(ctx, before, after)
    return {domain: items for domain, items in changes.items() if items}


def _old_dance(work, fps):
    """Hero at `fps` with an old-add-on dance; (file, snapshot before Make, pose before Make, probe frames)."""
    ctx = invariants.open_file(invariants.base_file(work, fps, seeded=False))
    scene = ctx.scene
    scene.frame_start, scene.frame_end = 1, 6 * fps
    scene.ky_bounce_follow, scene.ky_bounce_bpm = False, 120.0
    scene.ky_bounce_style, scene.ky_bounce_strength = "GROOVE", 1.0
    scene.ky_bounce_half = scene.ky_bounce_flip = False
    scene.ky_chest_bounce = True
    invariants._hide_meshes(ctx)
    frames = [1, fps // 2, 2 * fps, 3 * fps + 5, 6 * fps]
    snap, pose = invariants.snapshot(ctx), _pose(scene, ctx.hero, frames)
    ok, text = invariants.press("kyoushvi.make_bounce")
    if not ok:
        raise RuntimeError("the old add-on could not make the dance: %s" % text)
    path = work / ("old_dance_%d.blend" % fps)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    return path, snap, pose, frames


def main():
    args = _args()
    work = Path(tempfile.mkdtemp(prefix="q02_old_"))
    measure._boot(args.old_root)
    invariants.build_characters(work)
    made = {fps: _old_dance(work, fps) for fps in args.fps}
    measure._boot(THIS_ROOT)
    from setup_wizard.kyoushvi import bounce, results
    report, failed = {"old_root": str(Path(args.old_root).resolve()), "new_root": str(THIS_ROOT)}, []
    for fps, (path, snap_before, pose_before, frames) in made.items():
        ctx = invariants.open_file(path)
        scene, hero = ctx.scene, ctx.hero
        entry = {"update_lit": bool(results.changed(scene, hero, "dance")),
                 "record_has_arms": "arms" in json.loads(hero.get(bounce._TAG, "{}"))}
        scene.ky_bounce_strength = 1.5
        strip = bounce.bounce_strip(hero)
        curve = strip.fcurves.find("influence") if strip is not None else None
        influence = curve.keyframe_points[0].co.y if curve is not None and len(curve.keyframe_points) else None
        entry["strength_1_5_influence"] = None if influence is None else round(float(influence), 5)
        scene.ky_bounce_strength = 1.0
        ok, text = invariants.press("kyoushvi.clear_bounce")
        entry["clear"] = ok
        entry["clear_changes"] = _changes(ctx, snap_before, invariants.snapshot(ctx))
        entry["clear_pose_diff"] = _pose_diff(pose_before, _pose(scene, hero, frames))
        ok_update, _text = invariants.press("kyoushvi.make_bounce")
        record = json.loads(hero.get(bounce._TAG, "{}"))
        entry["update"] = ok_update
        entry["update_arms"] = (record.get("arms") or {}).get("bones", [])
        invariants.press("kyoushvi.clear_bounce")
        entry["update_clear_changes"] = _changes(ctx, snap_before, invariants.snapshot(ctx))
        entry["update_clear_pose_diff"] = _pose_diff(pose_before, _pose(scene, hero, frames))
        report["fps%d" % fps] = entry
        expectations = {
            "no red Update on open": not entry["update_lit"],
            "Strength 1.5 gives influence 0.75": entry["strength_1_5_influence"] == 0.75,
            "Clear exact": entry["clear"] and not entry["clear_changes"] and entry["clear_pose_diff"] < 1e-5,
            "Update makes the new dance": entry["update"] and bool(entry["update_arms"]),
            "Update then Clear exact": not entry["update_clear_changes"] and entry["update_clear_pose_diff"] < 1e-5,
        }
        for name, ok in expectations.items():
            print("%s %d fps: %s" % ("PASS" if ok else "FAIL", fps, name), flush=True)
            if not ok:
                failed.append("%d fps: %s" % (fps, name))
    text = json.dumps(report, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text, flush=True)
    print("Q-02 old file: %s" % ("FAILED " + "; ".join(failed) if failed else "PASSED"), flush=True)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
