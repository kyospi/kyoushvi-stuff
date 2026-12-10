# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-16 outcome measures for the semantic face layer: what the eyes and the face do, read from the result.

Spec: docs/kyoushvi/specs/Q-16.md. Findings SECONDARY-05, SECONDARY-16, PRODUCT-09 (AUDIT-10.json).

Pure functions (no bpy, unit-tested in tests/kyoushvi/q16_face_semantic_test.py), on samples in seconds so they read
the same at any fps:
    blinks(values, times, closed=0.5, opened=0.05) -> [Blink(start, end, closed_for, closing, opening)]
    per_minute(count, seconds) -> float
    darts(gazes, times, step=0.02) -> [Dart(start, end, size)]: quick gaze jumps (size in shares of a full look)
    gaze_error(wanted, got) -> degrees per sample, shares of a full look turned into degrees (FULL_LOOK_DEG)
    unmatched_controls(unmatched_keys, control_keys) -> sorted control ids with at least one key left unmatched
Blender scenarios (run as a script; nothing is saved, the harness results are opened read-only):

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q16_face.py -- \
        --root <checkout> [--out result.json]

prints one METRIC line per measure, on the add-on in <checkout> (default: this one), so the same script measures an
older checkout (the BEFORE numbers): Copy Motion Changli (WuWa) -> Nanally (NTE) with every semantic control of the
WuWa face animated (unmatched controls); Look at the camera on Yvonne (Endfield eyeballs), Changli (EyeTracker over
Pupil keys) and Nanally (CTRL-Eye-Aim over look keys) while the camera sweeps and the character turns (gaze error);
Auto blink and eye darts over 60 s on Changli (per minute, durations). A checkout without Make Eyes is measured as
it is: the eyes stay where they are and nothing blinks. Nothing here imports the add-on's Q-16 code to measure.
"""
import json
import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

FULL_LOOK_DEG = 25.0   # a gaze share of 1 is the eyes fully aside (eye_gaze's convention: 25 degrees)

# What a WuWa face can do, by meaning (the ground truth of the Copy Motion check): every key Changli has for each
# control, read from where its vertices move (21 Nov 2026, docs/kyoushvi/specs/Q-16.md). The vowels are counted
# too: Copy Motion matched them before Q-16 already.
WUWA_CONTROL_KEYS = {
    "BLINK": ("E_Close",), "WINK_L": ("E_Close.L",), "WINK_R": ("E_Close.R",),
    "EYES_HAPPY": ("E_Smile_L", "E_Smile_R"), "EYES_WIDE": ("E_Stare",), "EYES_HALF": ("E_Insipid",),
    "EYES_ANGRY": ("E_Anger",), "EYES_SAD": ("E_Sad",),
    "BROW_UP": ("B_Up_Add",), "BROW_DOWN": ("B_Down_Add",), "BROW_ANGRY": ("B_Anger",), "BROW_SAD": ("B_Sad",),
    "BROW_HAPPY": ("B_Happy",),
    "MOUTH_SMILE": ("M_Smile_L", "M_Smile_R"), "MOUTH_GRIN": ("M_Laugh",), "MOUTH_SAD": ("M_Ennui_L", "M_Ennui_R"),
    "MOUTH_ANGRY": ("M_Anger",), "MOUTH_SURPRISED": ("M_Scared",),
    "VOWEL_A": ("A",), "VOWEL_I": ("I",), "VOWEL_U": ("U",), "VOWEL_E": ("E",), "VOWEL_O": ("O",),
}
# The look keys go through the target's own eye control (the gaze), not key to key
WUWA_LOOK_KEYS = ("Pupil_Up", "Pupil_Down", "Pupil_L", "Pupil_R")


# ---------------------------------------------------------------- pure measures
@dataclass
class Blink:
    start: float       # seconds: the lid starts to close (value above `opened`)
    end: float         # open again
    closed_for: float  # seconds above `closed`
    closing: float     # seconds from start to the first sample above `closed`
    opening: float     # seconds from the last sample above `closed` to end


def blinks(values, times, closed=0.5, opened=0.05):
    """The blinks in a blink-key series (0 open, 1 closed) sampled at `times` (seconds, rising)."""
    found = []
    inside = None
    for index, value in enumerate(values):
        if inside is None and value > opened:
            inside = index
        elif inside is not None and value <= opened:
            span = range(inside, index)
            shut = [i for i in span if values[i] >= closed]
            if shut:
                start, end = times[max(inside - 1, 0)], times[index]
                found.append(Blink(start, end, times[shut[-1]] - times[shut[0]] + _step(times),
                                   times[shut[0]] - start, end - times[shut[-1]]))
            inside = None
    return found


def _step(times):
    return (times[-1] - times[0]) / (len(times) - 1) if len(times) > 1 else 0.0


def per_minute(count, seconds):
    return 60.0 * count / seconds if seconds > 0 else 0.0


@dataclass
class Dart:
    start: float   # seconds: the last sample before the jump
    end: float     # the first sample where it is done
    size: float    # shares of a full look between the gaze before and after


def darts(gazes, times, step=0.02):
    """Quick gaze jumps: runs of samples whose gaze moves more than `step` (shares of a full look) from the sample
    before. gazes: [(sideways, up)] at `times` (seconds)."""
    found = []
    run = None
    for index in range(1, len(gazes)):
        moved = math.hypot(gazes[index][0] - gazes[index - 1][0], gazes[index][1] - gazes[index - 1][1])
        if moved > step and run is None:
            run = index - 1
        elif moved <= step and run is not None:
            found.append(_dart(gazes, times, run, index - 1))
            run = None
    if run is not None:
        found.append(_dart(gazes, times, run, len(gazes) - 1))
    return found


def _dart(gazes, times, first, last):
    size = math.hypot(gazes[last][0] - gazes[first][0], gazes[last][1] - gazes[first][1])
    return Dart(times[first], times[last], size)


def gaze_error(wanted, got):
    """Degrees between wanted and measured gazes (shares of a full look), per sample."""
    return [math.hypot(w[0] - g[0], w[1] - g[1]) * FULL_LOOK_DEG for w, g in zip(wanted, got)]


def unmatched_controls(unmatched_keys, control_keys=None):
    """Control ids (WUWA_CONTROL_KEYS by default) with at least one of their keys among `unmatched_keys`."""
    control_keys = WUWA_CONTROL_KEYS if control_keys is None else control_keys
    left = set(unmatched_keys)
    return sorted(control for control, keys in control_keys.items() if set(keys) & left)


# ---------------------------------------------------------------- Blender scenarios
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
FILES = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
         "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend"}
_EYE_BONES = (("ORG-eye.L", "ORG-eye.R"), ("Eye.L", "Eye.R"), ("Bon_eyeball_L", "Bon_eyeball_R"))
# The look keys whose values say where key-driven eyes look: WuWa's EyeTracker drives the per-eye Pupil_*.L / .R keys
# (each moves one iris: half a look), the both-eye Pupil_* keys are the face sliders' own; NTE's control drives look_*.
_LOOK_KEYS = {"Changli": WUWA_LOOK_KEYS + tuple("%s.%s" % (key, side) for key in WUWA_LOOK_KEYS for side in "LR"),
              "Nanally": ("look_U", "look_D", "look_L", "look_R")}


def _open(name):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(HARNESS / FILES[name]), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    from setup_wizard.kyoushvi import performance_mode as pm
    return scene, pm.find_characters(scene)[0]


def _slider(rig, name):
    from setup_wizard.kyoushvi import face_sliders
    return face_sliders.slider_path(rig, face_sliders.prop_name(name))


def copy_unmatched():
    """Copy Motion Changli -> Nanally with every WuWa control animated: {"unmatched": [controls], "keys": [...]}."""
    import bpy
    from setup_wizard.kyoushvi import copy_motion, face_sliders
    scene, rig = _open("Changli")
    face_sliders.set_up(scene, rig)
    scene.frame_start, scene.frame_end = 1, 30
    home = face_sliders.owner(rig)
    for keys in WUWA_CONTROL_KEYS.values():
        for name in keys:
            prop = face_sliders.prop_name(name)
            for frame, value in ((1, 0.0), (15, 0.8), (30, 0.0)):
                home[prop] = value
                home.keyframe_insert('["%s"]' % prop, frame=frame, group="Face")
    item = copy_motion.capture(bpy.context, rig, 1, 30)
    scene, target = _open("Nanally")
    facts = copy_motion.apply(bpy.context, target, item, 1, "WHOLE", 0, False, True, False, False)
    keys = sorted(facts.get("unmatched") or [])
    return {"unmatched": unmatched_controls(keys), "keys": keys, "eyes": facts.get("eyes")}


def _key_directions(scene, rig, names):
    """{look key: (sideways, up) unit direction} from where each key moves its vertices (rig axes)."""
    import numpy as np
    from setup_wizard.kyoushvi import performance_mode as pm
    found = {}
    to_rig = np.array(rig.matrix_world.inverted())
    for obj in pm.character_meshes(scene, [rig]):
        keys = obj.data.shape_keys
        if keys is None:
            continue
        count = len(obj.data.vertices)
        base = np.empty(count * 3)
        keys.reference_key.data.foreach_get("co", base)
        matrix = (to_rig @ np.array(obj.matrix_world))[:3, :3]
        for name in names:
            block = keys.key_blocks.get(name)
            if block is None or name in found:
                continue
            moved = np.empty(count * 3)
            block.data.foreach_get("co", moved)
            delta = (moved - base).reshape(-1, 3) @ matrix.T
            size = np.linalg.norm(delta, axis=1)
            if size.max() < 1e-6:
                continue
            moved = size > 0.3 * size.max()
            mean = delta[moved].mean(axis=0)
            aside = math.hypot(mean[0], mean[2])
            whole = to_rig @ np.array(obj.matrix_world)
            spots = (base.reshape(-1, 3)[moved] @ whole[:3, :3].T + whole[:3, 3])[:, 0]
            share = 1.0 if spots.min() < -0.005 and spots.max() > 0.005 else 0.5   # one iris: half a look
            found[name] = (share * mean[0] / aside, share * mean[2] / aside, keys)
    return found


def _measured_gaze(context, rig, eyes, directions):
    """(sideways, up) the eyes show now: from the eyeballs' world forward axes in the head's frame, or from the
    evaluated look keys."""
    if eyes:
        sideways = up = 0.0
        for eye in eyes:
            parent = eye.parent
            local = (parent.matrix.inverted() @ eye.matrix).to_3x3()
            d = parent.bone.matrix_local.to_3x3() @ local.col[1]
            r = eye.bone.matrix_local.to_3x3().col[1]
            d.normalize()
            r.normalize()
            sideways += math.degrees(math.atan2(d.x, -d.y) - math.atan2(r.x, -r.y))
            up += math.degrees(math.asin(max(-1, min(1, d.z))) - math.asin(max(-1, min(1, r.z))))
        return sideways / len(eyes) / FULL_LOOK_DEG, up / len(eyes) / FULL_LOOK_DEG
    depsgraph = context.evaluated_depsgraph_get()
    sideways = up = 0.0
    for name, (x, z, keys) in directions.items():
        value = keys.evaluated_get(depsgraph).key_blocks[name].value
        sideways += value * x
        up += value * z
    return sideways, up


_GAZE_CONTROLS = ("EyeTracker", "CTRL-Eye-Aim", "Eye-Track-Master")


def _under_control(bone):
    while bone is not None:
        if bone.name in _GAZE_CONTROLS:
            return True
        bone = bone.parent
    return False


def eye_point(scene, rig, eyes_pair, look_keys=()):
    """(head pose bone, the middle of the eyes in rig rest space): the head is the eyes' first parent the gaze does
    not move (WuWa's Eye.L/R hang under EyeTracker, 3-4 cm in front of the face); for such eye controls the middle
    is that of the irises the look keys move."""
    import numpy as np
    from mathutils import Vector
    head = eyes_pair[0].parent
    while head is not None and _under_control(head):
        head = head.parent
    middle = (eyes_pair[0].bone.head_local + eyes_pair[1].bone.head_local) / 2.0
    if _under_control(eyes_pair[0]) and look_keys:
        from setup_wizard.kyoushvi import performance_mode as pm
        to_rig = np.array(rig.matrix_world.inverted())
        spots = []
        for obj in pm.character_meshes(scene, [rig]):
            keys = obj.data.shape_keys
            if keys is None:
                continue
            count = len(obj.data.vertices)
            base = np.empty(count * 3)
            keys.reference_key.data.foreach_get("co", base)
            base = base.reshape(-1, 3)
            whole = to_rig @ np.array(obj.matrix_world)
            for name in look_keys:
                block = keys.key_blocks.get(name)
                if block is None:
                    continue
                moved = np.empty(count * 3)
                block.data.foreach_get("co", moved)
                size = np.linalg.norm(moved.reshape(-1, 3) - base, axis=1)
                if size.max() > 1e-6:
                    chosen = base[size > 0.3 * size.max()]
                    spots.append((chosen @ whole[:3, :3].T + whole[:3, 3]).mean(axis=0))
        if spots:
            middle = Vector(np.mean(spots, axis=0).tolist())
    return head, middle


def _wanted_gaze(rig, eyes, camera):
    """(sideways, up) towards the camera from the middle of the eyes, in the head's rest frame (shares). `eyes`:
    eye_point(), or a pair of eye bones whose parent is the head."""
    if hasattr(eyes[1], "bone"):   # two eye bones
        head, middle = eyes[0].parent, (eyes[0].bone.head_local + eyes[1].bone.head_local) / 2.0
    else:
        head, middle = eyes
    at = head.matrix @ (head.bone.matrix_local.inverted() @ middle)
    target = rig.matrix_world.inverted() @ camera.matrix_world.translation
    d = head.bone.matrix_local.to_3x3() @ (head.matrix.to_3x3().inverted() @ (target - at))
    d.normalize()
    return (math.degrees(math.atan2(d.x, -d.y)) / FULL_LOOK_DEG,
            math.degrees(math.asin(max(-1, min(1, d.z)))) / FULL_LOOK_DEG)


def _turn(rig, frame, degrees):
    """Key the rig object turned `degrees` about Z from its rest turn at `frame` (any rotation mode)."""
    from mathutils import Quaternion
    if rig.rotation_mode == "QUATERNION":
        rest = rig.get("_q16_rest_q") or list(rig.rotation_quaternion)
        rig["_q16_rest_q"] = rest
        rig.rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.radians(degrees)) @ Quaternion(rest)
        rig.keyframe_insert("rotation_quaternion", frame=frame)
        return
    rest = rig.get("_q16_rest_z", rig.rotation_euler.z)
    rig["_q16_rest_z"] = rest
    rig.rotation_euler.z = rest + math.radians(degrees)
    rig.keyframe_insert("rotation_euler", index=2, frame=frame)


def _camera(scene, rig, eyes_pair):
    """A camera 1.6 m in front of the eyes that sweeps 12 degrees left to right and 8 down to up over 2 s, while
    the character turns 8 degrees the other way about Z: the eyes have to make up for both (up to 20 degrees)."""
    import bpy
    from mathutils import Vector
    world = rig.matrix_world
    middle = world @ ((eyes_pair[0].bone.head_local + eyes_pair[1].bone.head_local) / 2.0)
    forward = (world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    side = (world.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    camera = bpy.data.objects.new("Q16Camera", bpy.data.cameras.new("Q16Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.frame_start, scene.frame_end = 1, 60
    for frame, (a, b) in ((1, (-12.0, -8.0)), (30, (0.0, 0.0)), (60, (12.0, 8.0))):
        a, b = math.radians(a), math.radians(b)
        camera.location = middle + 1.6 * (forward * math.cos(a) * math.cos(b) + side * math.sin(a) * math.cos(b)
                                          + up * math.sin(b))
        camera.keyframe_insert("location", frame=frame)
    for frame, degrees in ((1, 8.0), (60, -8.0)):
        _turn(rig, frame, degrees)
    return camera


def look_error(name):
    """Look at the camera on one character: {"mean", "max" (degrees), "frames", "made": bool}."""
    import bpy
    scene, rig = _open(name)
    pair = next(([rig.pose.bones[a], rig.pose.bones[b]] for a, b in _EYE_BONES
                 if a in rig.pose.bones and b in rig.pose.bones), None)
    camera = _camera(scene, rig, pair)
    made = hasattr(bpy.ops.kyoushvi, "make_eyes") and hasattr(scene, "ky_eyes_look")
    if made:
        from setup_wizard.kyoushvi import face_sliders
        face_sliders.set_up(scene, rig)
        scene.ky_eyes_look, scene.ky_eyes_darts, scene.ky_eyes_blink = "CAMERA", False, False
        made = bpy.ops.kyoushvi.make_eyes() == {"FINISHED"}
    eyeballs = pair if name == "Yvonne" else []
    directions = {} if eyeballs else _key_directions(scene, rig, _LOOK_KEYS[name])
    eyes = eye_point(scene, rig, pair, _LOOK_KEYS.get(name, ()))
    errors = []
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        errors += gaze_error([_wanted_gaze(rig, eyes, camera)],
                             [_measured_gaze(bpy.context, rig, eyeballs, directions)])
    return {"mean": round(sum(errors) / len(errors), 2), "max": round(max(errors), 2), "frames": len(errors),
            "made": bool(made)}


def eyes_alive(name="Changli", seconds=60.0):
    """Auto blink and eye darts over `seconds` on one character: blinks and darts per minute, their timings."""
    import bpy
    from setup_wizard.kyoushvi import face_sliders
    scene, rig = _open(name)
    fps = 30.0
    scene.frame_start, scene.frame_end = 1, int(seconds * fps)
    made = hasattr(bpy.ops.kyoushvi, "make_eyes") and hasattr(scene, "ky_eyes_look")
    face_sliders.set_up(scene, rig)
    if made:
        scene.ky_eyes_look, scene.ky_eyes_darts, scene.ky_eyes_blink = "OFF", True, True
        made = bpy.ops.kyoushvi.make_eyes() == {"FINISHED"}
    blink = "E_Close"
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys
              and blink in o.data.shape_keys.key_blocks]
    directions = _key_directions(scene, rig, _LOOK_KEYS[name])
    values, gazes, times = [], [], []
    from setup_wizard.kyoushvi import bake   # core since S1-03: only the face meshes are evaluated per frame
    keep = meshes + [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys
                     and any(n in o.data.shape_keys.key_blocks for n in _LOOK_KEYS[name])]
    with bake.stepping(scene, [rig], keep=keep):
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            values.append(meshes[0].data.shape_keys.evaluated_get(depsgraph).key_blocks[blink].value)
            gazes.append(_measured_gaze(bpy.context, rig, [], directions))
            times.append((frame - scene.frame_start) / fps)
    found = blinks(values, times)
    jumps = darts(gazes, times)
    return {"made": bool(made), "blinks_per_minute": round(per_minute(len(found), seconds), 1),
            "blink_seconds": [round(min((b.end - b.start for b in found), default=0), 3),
                              round(max((b.end - b.start for b in found), default=0), 3)],
            "closing_faster": all(b.closing < b.opening for b in found),
            "darts_per_minute": round(per_minute(len(jumps), seconds), 1),
            "dart_seconds_max": round(max((d.end - d.start for d in jumps), default=0), 3),
            "dart_degrees": [round(min((d.size for d in jumps), default=0) * FULL_LOOK_DEG, 2),
                             round(max((d.size for d in jumps), default=0) * FULL_LOOK_DEG, 2)]}


def _raise(error):
    raise error


def main(argv):
    import addon_utils
    root = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv else Path(__file__).resolve().parents[3]
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    sys.path.insert(0, str(root))
    addon_utils.enable("setup_wizard", default_set=True, handle_error=_raise)
    import bpy
    try:   # the semantic layer registers itself once __init__ lists it; before the UI wiring, register it here
        from setup_wizard.kyoushvi import face_semantic
    except ImportError:
        face_semantic = None
        print("INFO %s has no face_semantic: measured as it is, without Q-16" % root, flush=True)
    if face_semantic is not None and not hasattr(bpy.types.Scene, "ky_eyes_look"):
        face_semantic.register()
    results = {"root": str(root)}
    results["copy"] = copy_unmatched()
    print("METRIC copy_unmatched_controls %d %s" % (len(results["copy"]["unmatched"]), results["copy"]["unmatched"]),
          flush=True)
    for name in ("Yvonne", "Changli", "Nanally"):
        results["look_" + name] = look_error(name)
        print("METRIC look_error_deg %s %s" % (name, results["look_" + name]), flush=True)
    results["alive"] = eyes_alive()
    print("METRIC eyes_alive Changli %s" % results["alive"], flush=True)
    if out is not None:
        out.write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
