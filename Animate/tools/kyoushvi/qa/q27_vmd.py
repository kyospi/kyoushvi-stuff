# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-27 outcome measures for a VMD dance on a character set up by Animate: feet, face, Clear, camera.

Spec: docs/kyoushvi/specs/Q-27.md. ROADMAP-10 row Q-27 / audit PRODUCT-06 verify text: "feet sliding <= 2 cm" and
">= 80 % of the VMD face morphs are mapped" on three characters; the thresholds live in the test, never here or in
the code under test.

What is measured is what the viewer sees, read from the deform bones:
- Feet where the dance plants them: MMD's own skeleton is posed by the file (motion_import.MMDPose) at the
  character's scale and where it stands. Its sole points (the heel just behind the ankle and the ball of the foot,
  on the floor at rest) and the character's (pose_library.Body: the heel and ball the paste holds, read from the
  ORG foot and toe bones the deform bones copy) are followed per frame. A source run is planted while the point
  stays within 1 cm of its lowest height and moves slower than 5 cm/s, for 0.08 s or more. "slide_m" is how far the
  character's same point moves sideways from where it was at the start of such a run (heels and balls, both feet,
  the worst run): a sole sliding over the floor. "ankle_slide_m" does the same with the ankles (DEF-foot head
  against MMD's ankle): a foot that pivots on its heel moves its ankle without sliding, so it is shown, not judged.
- Classic skate (Q-05's qa.metrics.foot_skate on the DEF-foot head, 1 cm band, 0.08 s) of the character and of the
  source ankle at the same scale: a dance with sliding steps skates in its own file, so both are reported.
- Face: the share of the VMD's animated morphs (weight above 0.01 somewhere) that reach a key of the character.
- Clear: keyops.fingerprint of the rig before the import and after Clear VMD Motion.
"Before" is the upstream button (setup_wizard/utilites/vmd_motion.apply_vmd through MMD Tools) on the same file,
measured the same way (it sets the scene to 30 fps and keys a new action).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q27_vmd.py -- \
        --root <checkout> --vmd <Motion.vmd> [--camera <Camera.vmd>] [--names Changli,Yvonne,Elyms,Laevatain]
        [--upstream] [--out result.json]

prints one METRIC line per character. Characters are opened read-only from E:/Keshii/Dev/test-runs
(KYOUSHVI_TEST_RUNS) and never saved; the VMD files are read where they are.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import bpy

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from qa import metrics  # noqa: E402
else:
    from . import metrics

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
FILES = {"Changli": RUNS / "WUTHERING_WAVES" / "Changli_result.blend",
         "Yvonne": RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend",
         "Elyms": RUNS / "runs2" / "NTE_ELYMS" / "Elyms_result.blend",
         "Laevatain": RUNS / "runs2" / "AKE_LAEVATAIN_PMX" / "Laevatain_result.blend",
         "Nanally": RUNS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"}
POSE_PACK = Path("E:/Keshii/Ngedit/3D Asset/ETC/MMD/Pose Pack")
DANCE = POSE_PACK / "NO BATIDÃO_by_花何百_d111df8934d042ce44ab9b267f23694c" / "NO BATIDÃO" / "Motion.vmd"
DANCE_CAMERA = DANCE.with_name("Camera.vmd")
BAND_M = 0.01            # a planted source ankle stays this close to its lowest height
STILL_M_S = 0.05         # and moves slower than this sideways
MIN_SECONDS = 0.08       # for at least this long


def available(names):
    return [name for name in names if FILES[name].is_file()]


def open_character(name):
    """Open a harness character's result file (never saved). Returns its rig."""
    bpy.ops.wm.open_mainfile(filepath=str(FILES[name]), load_ui=False)
    scene = bpy.context.scene
    rig = next(o for o in scene.objects if o.type == "ARMATURE" and o.get("gacha_game"))
    scene.use_preview_range = False
    return rig


def _horizontal(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def planted_runs(points, times, band=BAND_M, still=STILL_M_S, min_seconds=MIN_SECONDS):
    """[(first, last)] index runs where the point is within `band` of its lowest height and slower than `still`
    sideways (the speed of the step into each sample) for at least `min_seconds`."""
    ground = min(p[2] for p in points)
    runs, first = [], None
    for index, point in enumerate(points):
        slow = index == 0 or _horizontal(point, points[index - 1]) / (times[index] - times[index - 1]) <= still
        down = point[2] <= ground + band and slow
        if down and first is None:
            first = index
        if first is not None and (not down or index == len(points) - 1):
            last = index if down else index - 1
            if last > first and times[last] - times[first] >= min_seconds:
                runs.append((first, last))
            first = None
    return runs


def slide_in_runs(points, runs):
    """The worst sideways distance a point moves from where it stood at the start of each run."""
    worst = 0.0
    for first, last in runs:
        origin = points[first]
        for index in range(first, last + 1):
            worst = max(worst, _horizontal(points[index], origin))
    return worst


SOLE_HEEL_BACK = 0.1     # MMD units: the source heel point just behind the ankle, on the floor at rest
SOLE_BALL_SHARE = 0.7    # the source ball point 70 % of the way from the ankle to the toe tip, on the floor


def _source_offsets(motion_import, prefix):
    from mathutils import Vector
    ankle = motion_import.SKELETON[prefix + "足首"][1]
    toe = motion_import.SKELETON[prefix + "つま先"][1]
    heel = Vector((ankle.x, ankle.y + SOLE_HEEL_BACK, 0.0))
    ball = ankle + (toe - ankle) * SOLE_BALL_SHARE
    ball.z = 0.0
    return heel - ankle, ball - ankle


def source_points(motion_import, motion, rig, fps, start):
    """{"ankle.L", "heel.L", "ball.L", ... : [(x, y, z)]} of MMD's skeleton per scene frame from `start`, at the
    character's scale and where it stands at `start` (the import's placement)."""
    scene = bpy.context.scene
    pose = motion_import.MMDPose(motion)
    scale = motion_import.leg_scale(rig)
    scene.frame_set(start)
    from setup_wizard.kyoushvi import pose_library
    place = pose_library._placement(rig).copy()
    offsets = {side: _source_offsets(motion_import, prefix) for prefix, side in (("左", ".L"), ("右", ".R"))}
    out = {part + side: [] for part in ("ankle", "heel", "ball") for side in (".L", ".R")}
    for position in motion_import.item_frames(motion, fps):
        turns, heads = pose.at(position)
        for prefix, side in (("左", ".L"), ("右", ".R")):
            ankle = prefix + "足首"
            heel, ball = offsets[side]
            out["ankle" + side].append(tuple(place @ (heads[ankle] * scale)))
            out["heel" + side].append(tuple(place @ ((heads[ankle] + turns[ankle] @ heel) * scale)))
            out["ball" + side].append(tuple(place @ ((heads[ankle] + turns[ankle] @ ball) * scale)))
    return out


def target_points(rig, first, last):
    """The same points of the character per frame: DEF-foot head (ankle), and the heel and ball the paste holds
    (pose_library.Body on the ORG foot and toe bones)."""
    from setup_wizard.kyoushvi import pose_library
    scene = bpy.context.scene
    body = pose_library.Body(rig)
    reads = body.reads()
    out = {part + side: [] for part in ("ankle", "heel", "ball") for side in (".L", ".R")}
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        spots = body.points(pose_library.world_matrices(rig, reads))
        for side in (".L", ".R"):
            out["ankle" + side].append(tuple(rig.matrix_world @ rig.pose.bones["DEF-foot" + side].head))
            for part in ("heel", "ball"):
                out[part + side].append(tuple(spots[part + side]))
    return out


def feet_report(source, target, fps):
    """Planted slide of the soles (and of the ankles), classic skate of the character and of the source."""
    out = {"slide_m": 0.0, "planted_runs": 0, "ankle_slide_m": 0.0, "source_slide_m": 0.0, "skate_m": 0.0,
           "source_skate_m": 0.0}
    for key in sorted(source):
        count = min(len(source[key]), len(target[key]))
        src, tgt = source[key][:count], target[key][:count]
        times = [index / fps for index in range(count)]
        runs = planted_runs(src, times)
        if key.startswith("ankle"):
            out["ankle_slide_m"] = max(out["ankle_slide_m"], slide_in_runs(tgt, runs))
            out["skate_m"] = max(out["skate_m"], metrics.foot_skate(tgt, times, height=0.01, min_seconds=0.08).worst)
            out["source_skate_m"] = max(out["source_skate_m"],
                                        metrics.foot_skate(src, times, height=0.01, min_seconds=0.08).worst)
            continue
        out["planted_runs"] += len(runs)
        out["slide_m"] = max(out["slide_m"], slide_in_runs(tgt, runs))
        out["source_slide_m"] = max(out["source_slide_m"], slide_in_runs(src, runs))
    return {key: (round(value, 4) if isinstance(value, float) else value) for key, value in out.items()}


def measure_animate(name, vmd_path, camera_path=None, start=1):
    """Import the VMD with Animate on a harness character; feet, face, Clear and camera facts."""
    from setup_wizard.kyoushvi import jobs, keyops, motion_import, shorts_ready, vmd_format
    rig = open_character(name)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    before = keyops.fingerprint(rig)
    motion = vmd_format.read(str(vmd_path))
    source = source_points(motion_import, motion, rig, fps, start)
    started = time.perf_counter()
    facts = jobs.run_sync(motion_import.import_job(bpy.context, rig, str(vmd_path), start=start))
    seconds = time.perf_counter() - started
    entry = motion_import.record(rig)["imports"][-1]
    end = entry["end"]
    feet = feet_report(source, target_points(rig, start, end), fps)
    face = entry.get("face") or {"animated": 0, "mapped": 0, "unmapped": []}
    result = {"character": name, "game": str(rig.get("gacha_game", "")), "fps": fps, "frames": end - start + 1,
              "seconds": round(seconds, 1), "ik": facts.get("ik"), "contacts": facts.get("contacts"),
              "face_animated": face["animated"], "face_mapped": face["mapped"], "face_unmapped": face["unmapped"],
              "face_share": round(face["mapped"] / face["animated"], 3) if face["animated"] else None}
    result.update(feet)
    if camera_path is not None:
        camera, _message = motion_import.import_camera(bpy.context, str(camera_path), rig)
        note = shorts_ready.make_shot_ready(scene, "9:16", "FULL")
        result["camera"] = {"scene_camera": scene.camera.name, "kept": scene.camera == camera,
                            "safe": (motion_import.camera_record(camera) or {}).get("safe"), "note": note}
        motion_import.clear_camera(bpy.context, quiet=True)
    cleared = motion_import.clear_motion(bpy.context, rig)
    result["clear_exact"] = keyops.fingerprint(rig) == before
    result["clear_removed"] = cleared.removed
    return result


def measure_upstream(name, vmd_path, start=1):
    """The upstream button on the same character and file, measured the same way (MMD Tools required)."""
    from setup_wizard.kyoushvi import motion_import, vmd_format
    from setup_wizard.utilites import vmd_motion
    from setup_wizard.utils.optional_addons import find_addon
    if not find_addon("mmd_tools"):
        return {"character": name, "error": "MMD Tools is not installed"}
    rig = open_character(name)
    scene = bpy.context.scene
    motion = vmd_format.read(str(vmd_path))
    try:
        bones, morphs, skipped = vmd_motion.apply_vmd(bpy.context, rig, str(vmd_path), scale=0.08, start=start,
                                                       facial=True)
    except Exception as error:  # noqa: BLE001 - the upstream result is what is measured, also when it fails
        return {"character": name, "error": "%s: %s" % (type(error).__name__, error)}
    fps = scene.render.fps / scene.render.fps_base   # upstream sets 30
    source = source_points(motion_import, motion, rig, fps, start)
    end = start + len(source["ankle.L"]) - 1
    feet = feet_report(source, target_points(rig, start, end), fps)
    animated = motion_import.animated_morphs(motion)
    unmapped = set(filter(None, str(rig.get("setup_wizard_vmd_unmapped_morphs", "")).split(", ")))
    mapped = [m for m in animated if m not in unmapped]
    result = {"character": name, "fps": fps, "bones": bones, "morphs": morphs, "skipped_bones": skipped,
              "face_animated": len(animated), "face_mapped": len(mapped),
              "face_share": round(len(mapped) / len(animated), 3) if animated else None}
    result.update(feet)
    return result


def _main(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    options = {"--root": None, "--vmd": str(DANCE), "--camera": None, "--names": "Changli,Yvonne,Elyms,Laevatain",
               "--out": None}
    upstream = "--upstream" in args
    for index, word in enumerate(args):
        if word in options and index + 1 < len(args):
            options[word] = args[index + 1]
    if options["--root"]:
        sys.path.insert(0, options["--root"])
    import addon_utils
    addon_utils.enable("setup_wizard", default_set=True)
    addon_utils.enable("rigify", default_set=True)
    results = []
    for name in available(options["--names"].split(",")):
        if upstream:
            result = measure_upstream(name, options["--vmd"])
        else:
            result = measure_animate(name, options["--vmd"], options["--camera"])
        print("METRIC %s" % json.dumps(result, ensure_ascii=False), flush=True)
        results.append(result)
    if options["--out"]:
        with open(options["--out"], "w", encoding="utf-8") as handle:
            json.dump(results, handle, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    _main(sys.argv)
