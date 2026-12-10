# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-05 outcome measures for Copy Motion between body sizes: planted feet, toes, hands on hips, key density.

Spec: docs/kyoushvi/specs/Q-05.md. Findings MOTION-06, MOTION-08, MOTION-15, PRODUCT-10 (AUDIT-10.json); the
thresholds the test compares with come from their verify text and the ROADMAP-10 row (skate under 1 cm, lowest
foot/toe vertex no more than 5 mm below the floor, hands on hips within 1.5 cm, on average 1 key per 4 frames or
fewer within 0.5 deg, 3600 frames in under 30 s), never from the code under test.

What is measured is what the viewer sees: the deform bones and the skin, not the controls Copy Motion wrote.
- Skate: the DEF-foot head of each foot, per frame, through qa.metrics.foot_skate (1 cm contact band, 0.08 s).
- Toes: the sole vertices (weighted 90 % or more to the foot and toe bones) skinned by hand (WuWa meshes evaluate
  empty in a background run), their lowest height on every frame against the lowest on the rest pose (the floor
  the character stands on).
- Hands on hips: the gap between the palm (the middle of the DEF hand bone) and the nearest hip vertex (skin
  weighted 90 % or more to the spine, pelvis or thigh bones, beside the hip joint), skinned by hand, on the source
  and on the copy: the copy's gap may differ by the tolerance on the frames where the source's palm is on its hip.
- Keys: the keys the copy left on the copied channels per channel and frame, and how far the curves stray from a
  copy with a key on every frame (the angle between the two rotations on every whole and half frame).
Nothing here imports Copy Motion's contact or key code: the same functions measure an older checkout.

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q05_retarget.py -- \
        --root <checkout> [--out result.json] [--scenarios walk,squat,keys,long]

runs the scenarios on the add-on in <checkout> and prints one METRIC line each. Characters: Changli (WuWa), Yvonne
(Endfield), Elyms (NTE, runs2) and Nanally (NTE) from the harness results under E:/Keshii/Dev/test-runs
(KYOUSHVI_TEST_RUNS), opened and appended read-only, never saved.
"""
import inspect
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from qa import metrics  # noqa: E402
else:
    from . import metrics

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
FILES = {"Changli": RUNS / "WUTHERING_WAVES" / "Changli_result.blend",
         "Yvonne": RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend",
         "Elyms": RUNS / "runs2" / "NTE_ELYMS" / "Elyms_result.blend",
         "Nanally": RUNS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"}
CHARACTERS = ("Changli", "Yvonne", "Elyms", "Nanally")
FPS = 30                      # D-6
SQUAT_SECONDS = 1.6           # one squat, down and up
SQUAT_DEPTH = 0.16            # metres the hips go down
CONTACT_GAP = 0.04            # a source palm this close to its hip skin is "on the hip"
_FOOT = re.compile(r"^(DEF|ORG)-(foot|toe|toe_ik)\.(L|R)$")
_ANY = re.compile(r".")
_ARM = re.compile(r"(hand|arm|thumb|f_index|f_middle|f_ring|f_pinky|palm|elbow|shoulder|clavicle)", re.I)


def available(names=("Changli", "Yvonne", "Elyms")):
    return all(FILES[name].is_file() for name in names if name in FILES)


def _present(names):
    return tuple(name for name in names if FILES[name].is_file())


# ---------------------------------------------------------------- scene
def _rig_in(objects):
    return next(o for o in objects if o is not None and o.type == "ARMATURE" and o.get("gacha_game"))


def open_characters(names=("Changli", "Yvonne", "Nanally")):
    """The first character's result file opened (never saved) with the others appended beside it, 30 fps.
    Returns {name: rig}."""
    first = names[0]
    bpy.ops.wm.open_mainfile(filepath=str(FILES[first]), load_ui=False)
    scene = bpy.context.scene
    rigs = {first: _rig_in(scene.objects)}
    for offset, name in enumerate(names[1:], start=1):
        with bpy.data.libraries.load(str(FILES[name])) as (found, wanted):
            wanted.objects = list(found.objects)
        rig = _rig_in(wanted.objects)
        for obj in wanted.objects:
            if obj is not None and (obj is rig or obj.parent is rig or any(
                    m.type == "ARMATURE" and m.object is rig for m in getattr(obj, "modifiers", []))):
                scene.collection.objects.link(obj)
        rig.location.x += 1.2 * offset
        rigs[name] = rig
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.use_preview_range = False
    bpy.context.view_layer.update()
    return rigs


def meshes_of(rig):
    return [o for o in bpy.data.objects if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object is rig for m in o.modifiers)]


# ---------------------------------------------------------------- hand skinning
class Skin:
    """Vertices of a rig's meshes whose weight sits (90 % or more) on bones matching `pattern`, skinned by hand:
    linear blend of the posed bone matrices, read from the rig as evaluated. `keep(points, rig)` may filter the rest
    positions (armature space) further."""

    def __init__(self, rig, pattern, keep=None, avoid=None):
        self.rig = rig
        bones = rig.pose.bones
        rows, weights = [], []
        to_rig = rig.matrix_world.inverted()
        for mesh in meshes_of(rig):
            names = {g.index: g.name for g in mesh.vertex_groups if pattern.match(g.name) and g.name in bones}
            if not names:
                continue
            avoided = {g.index for g in mesh.vertex_groups if avoid is not None and avoid.search(g.name)}
            matrix = to_rig @ mesh.matrix_world
            for vertex in mesh.data.vertices:
                if avoided and any(g.group in avoided and g.weight > 0.0 for g in vertex.groups):
                    continue
                total = sum(g.weight for g in vertex.groups)
                mine = [(names[g.group], g.weight) for g in vertex.groups if g.group in names and g.weight > 0.0]
                share = sum(w for _n, w in mine)
                if total <= 0.0 or share < 0.9 * total:
                    continue
                rows.append(tuple(matrix @ vertex.co))
                weights.append(mine)
        self.rest = np.array(rows, dtype=np.float64).reshape(-1, 3)
        if keep is not None and len(self.rest):
            mask = keep(self.rest, rig)
            self.rest = self.rest[mask]
            weights = [w for w, m in zip(weights, mask) if m]
        self.bones = sorted({n for w in weights for n, _ in w})
        index = {n: i for i, n in enumerate(self.bones)}
        self.matrix = np.zeros((len(self.rest), len(self.bones)))
        for row, entries in enumerate(weights):
            share = sum(w for _n, w in entries)
            for name, weight in entries:
                self.matrix[row, index[name]] += weight / share
        self.rest_inv = {n: np.array(bones[n].bone.matrix_local.inverted()) for n in self.bones}

    def __len__(self):
        return len(self.rest)

    def world(self):
        """World positions of the vertices as the rig is evaluated now."""
        if not len(self.rest):
            return self.rest
        homo = np.c_[self.rest, np.ones(len(self.rest))]
        out = np.zeros((len(self.rest), 3))
        bones = self.rig.pose.bones
        for column, name in enumerate(self.bones):
            deform = np.array(bones[name].matrix) @ self.rest_inv[name]
            out += self.matrix[:, column:column + 1] * (homo @ deform.T)[:, :3]
        world = np.array(self.rig.matrix_world)
        return (np.c_[out, np.ones(len(out))] @ world.T)[:, :3]


def sole_skin(rig):
    return Skin(rig, _FOOT)


def hip_skin(rig):
    """The skin beside the hips: every vertex (body or clothes) that sits at rest beside a hip joint, from 5 cm below
    to 20 cm above it, out from 0.6 of half the hip width and within 2 half-widths front to back (excluding long rear
    tails or coats), carrying no weight of an arm or a hand."""
    bones = rig.pose.bones
    hips = [bones[n].bone.head_local for n in ("ORG-thigh.L", "ORG-thigh.R") if n in bones]
    if len(hips) < 2:
        return None
    half = (hips[0] - hips[1]).length / 2.0
    height = (hips[0].z + hips[1].z) / 2.0
    depth = (hips[0].y + hips[1].y) / 2.0

    def keep(points, _rig):
        return ((points[:, 2] > height - 0.05) & (points[:, 2] < height + 0.20)
                & (np.abs(points[:, 0]) > 0.6 * half) & (np.abs(points[:, 0]) < 3.0 * half)
                & (np.abs(points[:, 1] - depth) < 2.0 * half))
    return Skin(rig, _ANY, keep, avoid=_ARM)


def palm(rig, side):
    bone = rig.pose.bones.get("DEF-hand" + side) or rig.pose.bones.get("ORG-hand" + side)
    return rig.matrix_world @ ((bone.head + bone.tail) / 2.0)


# ---------------------------------------------------------------- source motions
WALK_CYCLE = 1.0       # seconds per cycle (two steps)
WALK_STEP = 0.24       # metres from one foot to the other at a step (a swing carries a foot twice as far)
WALK_STANCE = 0.6      # share of the cycle a foot is planted
WALK_LIFT = 0.06       # metres a swinging foot rises


def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


def make_planted_walk(rig, cycles=3):
    """A forward walk with truly planted feet on `rig` from frame 1: the legs in IK, each foot_ik keyed on every
    frame and still while it is down (WALK_STANCE of the cycle), the torso moving forward at the mean speed of the
    feet. Its own skate is 0 by construction (the Walk generator's walk slides, Q-01; the copy is measured against
    a source that does not). Returns (first, last)."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    bones = rig.pose.bones
    for name in ("thigh_parent.L", "thigh_parent.R"):
        bones[name]["IK_FK"] = 0.0
        bones[name].keyframe_insert('["IK_FK"]', frame=1)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    world = rig.matrix_world
    forward = (world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    forward.z = 0.0
    forward.normalize()
    rest = {name: world @ bones[name].matrix for name in ("torso", "foot_ik.L", "foot_ik.R")}
    last = int(round(cycles * WALK_CYCLE * fps)) + 1
    phases = {"foot_ik.L": 0.0, "foot_ik.R": 0.5}

    def travel(name, t):
        cycle = t / WALK_CYCLE + phases[name]
        done, part = math.floor(cycle), cycle - math.floor(cycle)
        swing = 0.0 if part < WALK_STANCE else _smooth((part - WALK_STANCE) / (1.0 - WALK_STANCE))
        lift = 0.0 if part < WALK_STANCE else WALK_LIFT * math.sin(math.pi * (part - WALK_STANCE) / (1.0 - WALK_STANCE))
        return 2.0 * WALK_STEP * (done + swing), lift
    speed = 2.0 * WALK_STEP / WALK_CYCLE
    samples = [i / fps for i in range(max(1, int(round(WALK_CYCLE * fps))))]
    centre = sum((travel("foot_ik.L", t)[0] + travel("foot_ik.R", t)[0]) / 2.0 - speed * t
                 for t in samples) / len(samples)
    for frame in range(1, last + 1):
        t = (frame - 1) / fps
        torso = rest["torso"].copy()
        torso.translation = (rest["torso"].translation + forward * (speed * t + centre)
                             + Vector((0.0, 0.0, -0.04 + 0.01 * math.cos(4.0 * math.pi * t / WALK_CYCLE))))
        _key_bone_matrix(rig, "torso", torso, frame)
        for name in phases:
            distance, lift = travel(name, t)
            foot = rest[name].copy()
            foot.translation = rest[name].translation + forward * distance + Vector((0.0, 0.0, lift))
            _key_bone_matrix(rig, name, foot, frame)
    return 1, last


def _key_bone_matrix(rig, name, world, frame):
    bone = rig.pose.bones[name]
    bone.matrix = rig.matrix_world.inverted() @ world
    bpy.context.view_layer.update()
    bone.keyframe_insert("location", frame=frame)
    bone.keyframe_insert("rotation_quaternion" if bone.rotation_mode == "QUATERNION" else "rotation_euler",
                         frame=frame)


def make_squat(rig, squats=2):
    """Two squats with both palms on the hips: the legs and arms in IK, feet planted (their IK controls not keyed),
    the torso going SQUAT_DEPTH down and up, the hands keyed on every frame on the side of the hips, palm touching
    the skin. Returns (first, last)."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    bones = rig.pose.bones
    for name in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R"):
        bones[name]["IK_FK"] = 0.0
        bones[name].keyframe_insert('["IK_FK"]', frame=1)
    skin = hip_skin(rig)
    last = int(round(squats * SQUAT_SECONDS * fps)) + 1
    scene.frame_set(1)
    bpy.context.view_layer.update()
    torso = bones["torso"]
    rest_hand = {side: rig.matrix_world @ bones["hand_ik" + side].matrix for side in (".L", ".R")}
    wrist_offset = {side: (rig.matrix_world @ bones["hand_ik" + side].head) - palm(rig, side)
                    for side in (".L", ".R")}
    for frame in range(1, last + 1):
        t = (frame - 1) / fps
        down = SQUAT_DEPTH * 0.5 * (1.0 - math.cos(2.0 * math.pi * t / SQUAT_SECONDS))
        torso.location = (0.015 * math.sin(2.0 * math.pi * t / SQUAT_SECONDS), 0.0, -down)
        torso.keyframe_insert("location", frame=frame)
        scene.frame_set(frame)
        skin_now = skin.world()
        for side, sign in ((".L", 1.0), (".R", -1.0)):
            hip = rig.matrix_world @ bones["ORG-thigh" + side].head
            side_skin = skin_now[(skin_now[:, 0] - hip.x) * sign > 0.0]   # .L is +X (the rig is not turned)
            band = side_skin[np.abs(side_skin[:, 2] - (hip.z + 0.07)) < 0.02]
            near = band if len(band) else side_skin[np.argsort(np.abs(side_skin[:, 2] - (hip.z + 0.07)))[:40]]
            outer = near[np.argmax(np.abs(near[:, 0] - hip.x))]
            goal_palm = Vector(outer) + Vector((0.012 * sign, 0.0, 0.0))
            world = rest_hand[side].copy()
            world.translation = goal_palm + wrist_offset[side]
            _key_bone_matrix(rig, "hand_ik" + side, world, frame)
    return 1, last


# ---------------------------------------------------------------- copy (works on old and new checkouts)
def copy(source, target, first, last, every=False, limbs="IK"):
    """Copy Motion from `source` onto `target` over [first, last], face and hair off, movement on, through the same
    job the button runs. every: the scene's Every-frame keys option (D-5; off = thinned keys, the default). On a
    checkout without Limbs (before Q-05) it is left out (FK). Returns (facts, seconds)."""
    from setup_wizard.kyoushvi import copy_motion, jobs
    scene = bpy.context.scene
    if hasattr(scene, "ky_keys_every_frame"):
        scene.ky_keys_every_frame = bool(every)
    kwargs = {"part": "WHOLE", "face": False, "move": True, "hair": False}
    if "limbs" in inspect.signature(copy_motion.copy_job).parameters:
        kwargs["limbs"] = limbs
    started = time.perf_counter()
    facts = jobs.run_sync(copy_motion.copy_job(bpy.context, source, target, first, last, **kwargs))
    return facts, time.perf_counter() - started


# ---------------------------------------------------------------- measures
def feet_measures(rig, first, last):
    """{"skate_m": worst slide of a planted DEF-foot head (both feet), "deepest_m": the lowest sole vertex against
    the rest floor (negative: below it), "frames": n}."""
    scene = bpy.context.scene
    skin = sole_skin(rig)
    rest_floor = None
    saved = scene.frame_current
    # rest floor: the lowest sole vertex with the rig in its rest pose
    pose_position = rig.data.pose_position
    rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    rest_floor = float(skin.world()[:, 2].min()) if len(skin) else 0.0
    rig.data.pose_position = pose_position
    feet = {side: [] for side in (".L", ".R")}
    lowest = []
    times = []
    fps = scene.render.fps / scene.render.fps_base
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        times.append((frame - first) / fps)
        for side in feet:
            bone = rig.pose.bones["DEF-foot" + side]
            feet[side].append(tuple(rig.matrix_world @ bone.head))
        if len(skin):
            lowest.append(float(skin.world()[:, 2].min()))
    scene.frame_set(saved)
    skates = [metrics.foot_skate(points, times, height=0.01, min_seconds=0.08) for points in feet.values()]
    worst = max(s.worst for s in skates)
    contacts = sum(len(s.per_contact) for s in skates)
    deepest = (min(lowest) - rest_floor) if lowest else 0.0
    return {"skate_m": round(worst, 4), "contacts": contacts, "deepest_m": round(deepest, 4),
            "frames": last - first + 1}


def hand_gaps(rig, first, last):
    """Per frame and side, the distance from the palm to the nearest hip vertex on that side (metres)."""
    scene = bpy.context.scene
    skin = hip_skin(rig)
    out = {".L": [], ".R": []}
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        points = skin.world()
        for side in out:
            spot = np.array(tuple(palm(rig, side)))
            out[side].append(float(np.min(np.linalg.norm(points - spot, axis=1))))
    return out


def hands_measure(source_gaps, target_gaps):
    """The largest |target gap - source gap| over the frames where the source's palm is on its hip."""
    worst, frames = 0.0, 0
    for side in source_gaps:
        for a, b in zip(source_gaps[side], target_gaps[side]):
            if a <= CONTACT_GAP:
                worst = max(worst, abs(b - a))
                frames += 1
    return {"hands_m": round(worst, 4), "hand_frames": frames}


_TRANSFORM = re.compile(
    r'^pose\.bones\["([^"]+)"\]\.(rotation_quaternion|rotation_euler|rotation_axis_angle|location)$'
)


def channel_values(rig, first, last, step=0.5):
    """{(bone, prop): (n, width) values of the rig's own F-curves on frames first..last every `step`}."""
    from setup_wizard.kyoushvi import keyops
    found = {}
    frames = np.arange(first, last + 1e-9, step)
    for curve in keyops.fcurves(rig):
        match = _TRANSFORM.match(curve.data_path)
        if not match:
            continue
        key = (match.group(1), match.group(2))
        found.setdefault(key, {})[curve.array_index] = np.array([curve.evaluate(f) for f in frames])
    return {key: np.stack([series[i] for i in sorted(series)], axis=1) for key, series in found.items()}


def _quats(prop, values, mode):
    if prop == "rotation_quaternion":
        return values
    if prop == "rotation_axis_angle":
        return np.array([tuple(Quaternion(Vector(v[1:]), v[0])) for v in values])
    return np.array([tuple(Euler(v, mode).to_quaternion()) for v in values])


def keys_measure(rig, first, last, dense):
    """Keys per channel and frame on the copied transform channels in [first, last], and the largest angle (deg) /
    distance (mm) between these curves and `dense` (channel_values of an every-frame copy) on every whole and half
    frame."""
    from setup_wizard.kyoushvi import keyops
    keys = channels = 0
    written = {(entry.data_path, entry.index) for entry in keyops.owned(rig, "copy")}   # what Copy Motion wrote
    for curve in keyops.fcurves(rig):
        match = _TRANSFORM.match(curve.data_path)
        if not match or (curve.data_path, curve.array_index) not in written:
            continue
        co = np.empty(2 * len(curve.keyframe_points))
        curve.keyframe_points.foreach_get("co", co)
        frames = co[0::2]
        keys += int(np.count_nonzero((frames >= first - 0.01) & (frames <= last + 0.01)))
        channels += 1
    now = channel_values(rig, first, last)
    worst_deg = worst_mm = 0.0
    worst_channel = ""
    scale = max(rig.matrix_world.to_scale())
    for (bone, prop), values in dense.items():
        mine = now.get((bone, prop))
        if mine is None:
            continue
        if prop == "location":
            worst_mm = max(worst_mm, float(np.max(np.linalg.norm(mine - values, axis=1))) * scale * 1000.0)
            continue
        mode = rig.pose.bones[bone].rotation_mode
        a, b = _quats(prop, values, mode), _quats(prop, mine, mode)
        a = a / np.linalg.norm(a, axis=1, keepdims=True)
        b = b / np.linalg.norm(b, axis=1, keepdims=True)
        dot = np.clip(np.abs(np.sum(a * b, axis=1)), 0.0, 1.0)
        angle = float(np.degrees(2.0 * np.arccos(dot)).max())
        if angle > worst_deg:
            worst_deg, worst_channel = angle, "%s %s at %.1f" % (bone, prop, first + 0.5 * int(np.argmax(
                np.degrees(2.0 * np.arccos(dot)))))
    frames = last - first + 1
    return {"keys_per_frame": round(keys / max(1, channels * frames), 4), "channels": channels,
            "deviation_deg": round(worst_deg, 4), "deviation_mm": round(worst_mm, 3), "worst": worst_channel}


# ---------------------------------------------------------------- scenarios
def scenario_walk():
    """Changli walks forward with planted feet (make_planted_walk); copied onto Yvonne, Elyms (and Nanally when
    present) with the button's defaults (IK limbs where the checkout has them, thinned keys)."""
    names = _present(("Changli", "Yvonne", "Elyms", "Nanally"))
    rigs = open_characters(names)
    first, last = make_planted_walk(rigs["Changli"])
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = first, last
    out = {}
    for name in names[1:]:
        facts, seconds = copy(rigs["Changli"], rigs[name], first, last)
        out[name] = dict(feet_measures(rigs[name], first, last), seconds=round(seconds, 2),
                         ik=facts.get("ik", []), ik_error_mm=facts.get("ik_error_mm"))
    out["Changli (source)"] = feet_measures(rigs["Changli"], first, last)
    return out


def scenario_squat():
    """Yvonne squats with her palms on her hips; copied onto Changli, Elyms (and Nanally when present)."""
    names = _present(("Yvonne", "Changli", "Elyms", "Nanally"))
    rigs = open_characters(names)
    first, last = make_squat(rigs["Yvonne"])
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = first, last
    source_gaps = hand_gaps(rigs["Yvonne"], first, last)
    out = {"Yvonne (source)": dict(feet_measures(rigs["Yvonne"], first, last),
                                    on_hip_frames=sum(g <= CONTACT_GAP for s in source_gaps.values() for g in s))}
    for name in names[1:]:
        facts, seconds = copy(rigs["Yvonne"], rigs[name], first, last)
        out[name] = dict(feet_measures(rigs[name], first, last),
                         **hands_measure(source_gaps, hand_gaps(rigs[name], first, last)),
                         seconds=round(seconds, 2), ik=facts.get("ik", []))
    return out


def scenario_keys():
    """Key density and deviation: the walk copied from Changli onto Yvonne, Elyms (and Nanally when present) with a
    key on every frame, cleared, then copied again with sparse keys (on a checkout without Keys both copies key every
    frame). Elyms and Nanally since LOW 11 of the 26 Nov review: their rigs keep the IK switch and key the legs
    differently from Yvonne."""
    from setup_wizard.kyoushvi import keyops
    names = _present(("Changli", "Yvonne", "Elyms", "Nanally"))
    rigs = open_characters(names)
    first, last = make_planted_walk(rigs["Changli"])
    out = {}
    for name in names[1:]:
        copy(rigs["Changli"], rigs[name], first, last, every=True)
        dense = channel_values(rigs[name], first, last)
        keyops.clear_owned(rigs[name], "copy")   # back to before the copy: the same copy again, thinned
        copy(rigs["Changli"], rigs[name], first, last, every=False)
        out[name] = keys_measure(rigs[name], first, last, dense)
    return out


class _Phases:
    """Seconds per phase of a job's steps, read off the progress text each step yields ("copying frame 12" ->
    "copying frame"); what follows the last step (the job's commit) is "commit"."""

    def __init__(self):
        self.seconds, self.last = {}, None

    def wrap(self, steps):
        clock = time.perf_counter
        mark = clock()
        iterator = iter(steps)
        while True:
            try:
                value = next(iterator)
            except StopIteration as stop:
                self._add("last step", clock() - mark)
                self.last = clock()
                return stop.value
            text = re.sub(r"[\d ,.]+$", "", str(getattr(value, "text", "") or "")) or "step"
            text = re.sub(r" frame$", "", re.sub(r"^(reading) .*", r"\1", text))
            self._add(text, clock() - mark)
            yield value
            mark = clock()

    def _add(self, name, seconds):
        self.seconds[name] = self.seconds.get(name, 0.0) + seconds

    def report(self, end):
        found = {name: round(value, 2) for name, value in self.seconds.items()}
        if self.last is not None:
            found["commit"] = round(end - self.last, 2)
        return found


def scenario_long(frames=3600):
    """MOTION-15: 3600 frames Changli -> Yvonne with hair off, as the s1_50 test keys Changli; the button's
    defaults (on this checkout), with the seconds per phase of the job."""
    from setup_wizard.kyoushvi import character, copy_motion, face_sliders
    rigs = open_characters(("Changli", "Yvonne"))
    scene = bpy.context.scene
    changli, yvonne = rigs["Changli"], rigs["Yvonne"]
    scene.frame_start, scene.frame_end = 1, frames
    face_sliders.set_up(scene, changli)
    owner = face_sliders.owner(changli)
    for frame in range(1, frames + 1, 15):
        phase = frame / 30.0
        for name, axis, amount in (("upper_arm_fk.L", (0, 1, 0), 40), ("upper_arm_fk.R", (0, 1, 0), 35),
                                   ("forearm_fk.L", (1, 0, 0), 30), ("chest", (1, 0, 0), 10),
                                   ("head", (0, 0, 1), 15), ("thigh_fk.L", (1, 0, 0), 20)):
            bone = changli.pose.bones[name]
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = Quaternion(axis, math.radians(amount * math.sin(phase * 2.1 + len(name))))
            bone.keyframe_insert("rotation_quaternion", frame=frame)
        torso = changli.pose.bones["torso"]
        torso.location = (0.02 * math.sin(phase), 0.0, 0.03 * math.sin(phase * 3))
        torso.keyframe_insert("location", frame=frame)
        for key in ("A", "M_Smile_L", "E_Close"):
            prop = face_sliders.prop_name(key)
            if prop in owner:
                owner[prop] = 0.5 + 0.5 * math.sin(phase * 1.7 + len(key))
                owner.keyframe_insert('["%s"]' % prop, frame=frame)
    character.pick(bpy.context, yvonne)
    scene.ky_copy_source = changli
    scene.ky_copy_hair = False
    phases = _Phases()
    made = copy_motion.copy_job

    def timed_job(*args, **kwargs):   # the button's own job, its steps timed
        job = made(*args, **kwargs)
        job.steps = phases.wrap(job.steps)
        return job
    copy_motion.copy_job = timed_job
    try:
        started = time.perf_counter()
        result = bpy.ops.kyoushvi.copy_motion()
        seconds = time.perf_counter() - started
    finally:
        copy_motion.copy_job = made
    return {"Yvonne": {"result": sorted(result), "seconds": round(seconds, 2), "frames": frames,
                       "phases": phases.report(started + seconds),
                       "every_frame": bool(getattr(scene, "ky_keys_every_frame", True)),
                       "limbs": getattr(scene, "ky_copy_limbs", "FK")}}


SCENARIOS = {"walk": scenario_walk, "squat": scenario_squat, "keys": scenario_keys, "long": scenario_long}


def run_scenarios(names=("walk", "squat", "keys")):
    results = {}
    for name in names:
        started = time.perf_counter()
        results[name] = SCENARIOS[name]()
        results[name]["_seconds"] = round(time.perf_counter() - started, 1)
        print("METRIC q05 %s %s" % (name, json.dumps(results[name], sort_keys=True)), flush=True)
    return results


def _main(argv):
    import argparse
    import addon_utils
    import tempfile
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--out", default="")
    parser.add_argument("--scenarios", default="walk,squat,keys")
    args = parser.parse_args(argv)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="q05_qa_"))
    sys.path.insert(0, args.root)

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("ADDON", setup_wizard.__file__, flush=True)
    results = run_scenarios([n for n in args.scenarios.split(",") if n])
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    _main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
