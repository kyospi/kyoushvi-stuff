# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""VMD motion and VMD camera for characters set up by Animate (Beta; ROADMAP-10 Q-27, audit PRODUCT-06).

Kyoushvi's decision (26 Nov 2026): "vmd saja, bvh tidak perlu" and "ikut dibuat kamera vmd". Spec:
docs/kyoushvi/specs/Q-27.md.

The upstream utility (setup_wizard/utilites/vmd_motion.py, button "Apply VMD Motion") hands a VMD to MMD Tools'
VMDImporter with a bone name map. That needs MMD Tools, writes a new action (the old one only kept as a fake
user), turns MMD's local rotations into the rig's bone frames as if the rig stood in MMD's rest pose (so A-pose
arms at another angle stay too high or too low), keys MMD's 30 fps over the scene, sets the scene to 30 fps and
does not go through the key ledger. Animate keeps the idea and does the rest itself:

- Reading: vmd_format.py (no MMD Tools needed; when it is installed the test checks both readers agree).
- Body: MMD's skeleton is posed in MMD's own way (semi-standard bones, the shoulder and waist cancel bones, the
  leg IK solved from 足ＩＫ / つま先ＩＫ with the knee as a hinge, IK on/off from the property keys), then every
  bone's turn in the world is handed to the Pose & Motion Library's paste (copy_motion.apply_steps) as a library
  motion item: the turns are matched by rest direction (pose_library._Desire), so other A-pose angles, shoulders
  and proportions work; the hip moves are scaled by the leg length (MMD's leg against the character's); arms and
  legs end in IK with planted feet held still (Q-05). The scene's frame rate stays: the VMD's 30 fps keys are
  evaluated with their own Bezier curves at each scene frame.
- Face: the VMD's morphs are named in MMD's words (まばたき, あ, 笑い, ...); MORPH_ALIASES and the side / number
  variants turn them into the names Copy Motion's face matching understands (copy_motion.face_map: vowels, mouth
  expressions and the semantic eye and brow controls of Q-16), which then finds the character's own keys.
- Keys: every key is owned by FEATURE in the key ledger (keyops). Clear VMD Motion takes exactly those out: the
  keys they covered come back, the keys of every other feature and the user's stay bit for bit.
- Camera: Camera.vmd becomes its own camera ("Animate VMD Camera"), keyed on every scene frame from MMD's camera
  (target point, rotation, distance, vertical view angle) in metres at the character's scale, placed where the
  character stands. It is the shot camera: Make Shot Ready films through it and never moves it (S1-81: Animate
  never moves a camera that is not its own); only the render size and the MP4 output follow the format. Frames
  where the characters leave the format's safe zone are counted and shown, never fixed. Clear VMD Camera removes
  it and gives the scene its earlier camera back.
"""
import json
import math
import os
import re

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from setup_wizard.kyoushvi.activity import Operator
from bpy_extras.io_utils import ImportHelper
from mathutils import Euler, Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import (activity, character, character_profile, copy_motion, face_sliders, jobs, keyops,
                                   lipsync, mouth_shapes, pose_library, vmd_format)
from setup_wizard.kyoushvi import library_store as store

FEATURE = "vmd"                      # keyops owner of every key Import VMD Motion writes on a character
CAMERA_FEATURE = "vmd.camera"        # keyops owner of the VMD camera's keys (on the camera and its data)
RECORD = "ky_vmd"                    # on the rig: JSON {"schema": 1, "imports": [...]} of what was imported
CAMERA_KEY = "ky_vmd_camera"         # on the camera object: JSON of the VMD camera (file, frames, scale, safe zone)
SCENE_CAMERA_KEY = "ky_vmd_camera_before"   # on the scene: the camera the scene filmed through before the VMD one
CAMERA_NAME = "Animate VMD Camera"
SCHEMA = 1
SENSOR_HEIGHT = 24.0                 # mm, with a vertical sensor fit: MMD's view angle is the vertical one
ANIMATED = 0.01                      # a morph whose weight never passes this is not animated (not counted)

# ---------------------------------------------------------------- MMD's skeleton
# The semi-standard (準標準) bones a dance motion keys, with their rest heads in MMD units (x, y, z: left handed,
# Y up, the model faces -Z, its left side at +X). Measured on 27 Nov 2026 as the mean of five official MMD models
# from Kyoushvi's asset folder (read-only, through MMD Tools' PMX reader): WuWa 鳴潮_愛彌斯, Augusta, 鳴潮_千咲,
# 鳴潮_琳奈 (Kuro Games) and HSR 流萤 (HoYoverse). Their arms hang 35.6-37.9 deg below level (mean 36.7); a dance
# made for MMD models assumes that rest pose. A last finger joint points like the joint before it.
_CENTRAL = (
    ("全ての親", None, (0.0, 0.0, 0.0)),
    ("センター", "全ての親", (0.0, 10.93, 0.0)),
    ("グルーブ", "センター", (0.0, 11.14, 0.0)),
    ("腰", "グルーブ", (0.0, 11.94, 0.38)),
    ("上半身", "腰", (0.0, 12.42, -0.09)),
    ("上半身2", "上半身", (0.0, 14.52, -0.20)),
    ("首", "上半身2", (0.0, 17.02, 0.55)),
    ("頭", "首", (0.0, 18.00, 0.38)),
    ("頭先", "頭", (0.0, 19.30, 0.38)),          # not a bone of the files: the head's tip, for its direction
    ("下半身", "腰", (0.0, 12.41, -0.09)),
)
# (name, parent, head, cancel): the left side; the right side mirrors x. A cancel bone takes the inverse of the
# named bone's own turn (MMD's 付与 at -1): the arm does not follow 肩P, the legs do not follow 腰.
_SIDE = (
    ("肩P", "上半身2", (0.20, 16.59, 0.57), None),
    ("肩", "肩P", (0.20, 16.59, 0.57), None),
    ("肩C", "肩", (1.26, 16.52, 0.70), "肩P"),
    ("腕", "肩C", (1.26, 16.52, 0.70), None),
    ("腕捩", "腕", (2.58, 15.52, 0.58), None),
    ("ひじ", "腕捩", (3.45, 14.87, 0.47), None),
    ("手捩", "ひじ", (4.72, 13.89, 0.35), None),
    ("手首", "手捩", (5.57, 13.25, 0.26), None),
    ("親指０", "手首", (5.50, 13.18, 0.15), None),
    ("親指１", "親指０", (5.73, 12.85, -0.19), None),
    ("親指２", "親指１", (5.93, 12.62, -0.27), None),
    ("人指１", "手首", (6.16, 12.80, -0.05), None),
    ("人指２", "人指１", (6.46, 12.54, -0.07), None),
    ("人指３", "人指２", (6.67, 12.35, -0.08), None),
    ("中指１", "手首", (6.19, 12.80, 0.14), None),
    ("中指２", "中指１", (6.54, 12.51, 0.12), None),
    ("中指３", "中指２", (6.76, 12.29, 0.10), None),
    ("薬指１", "手首", (6.17, 12.79, 0.33), None),
    ("薬指２", "薬指１", (6.48, 12.53, 0.31), None),
    ("薬指３", "薬指２", (6.70, 12.35, 0.29), None),
    ("小指１", "手首", (6.11, 12.76, 0.49), None),
    ("小指２", "小指１", (6.34, 12.59, 0.47), None),
    ("小指３", "小指２", (6.52, 12.45, 0.45), None),
    ("腰キャンセル", "下半身", (0.93, 11.55, 0.05), "腰"),
    ("足", "腰キャンセル", (0.93, 11.55, 0.05), None),
    ("ひざ", "足", (1.02, 6.51, 0.25), None),
    ("足首", "ひざ", (1.11, 1.44, 0.92), None),
    ("つま先", "足首", (1.07, 0.13, -0.92), None),
    ("足IK親", "全ての親", (1.11, 0.0, 0.94), None),
    ("足ＩＫ", "足IK親", (1.11, 1.44, 0.92), None),
    ("つま先ＩＫ", "足ＩＫ", (1.07, 0.13, -0.92), None),
)
SIDES = (("左", ".L", 1.0), ("右", ".R", -1.0))
_CANCELS_CENTRAL = {"腰"}   # cancel sources without a side prefix
KNEE_MIN = math.radians(0.5)  # MMD's knee limit: it never bends backwards, nor fully straight


def _skeleton():
    """{name: (parent, head Vector in Blender axes, cancel source or None)} in parents-first order."""
    bones = {}
    for name, parent, head in _CENTRAL:
        bones[name] = (parent, to_blender(head), None)
    side_names = {entry[0] for entry in _SIDE}
    for prefix, _suffix, sign in SIDES:
        for name, parent, (x, y, z), cancel in _SIDE:
            full_parent = prefix + parent if parent in side_names else parent
            source = None
            if cancel is not None:
                source = cancel if cancel in _CANCELS_CENTRAL else prefix + cancel
            bones[prefix + name] = (full_parent, to_blender((x * sign, y, z)), source)
    return bones


def to_blender(vector):
    """An MMD position or offset (x, y, z) in Blender's axes: (x, z, y) (Z up, the model facing -Y)."""
    x, y, z = vector
    return Vector((x, z, y))


def rotation_to_blender(rotation):
    """An MMD bone turn (x, y, z, w) as a Blender quaternion: the same turn seen through the y/z swap (a mirror, so
    the angle changes sign): (w, -x, -z, -y)."""
    x, y, z, w = rotation
    return Quaternion((w, -x, -z, -y)).normalized()


SKELETON = _skeleton()
MMD_HIP_HEIGHT = SKELETON["左足"][1].z                       # the hip joints above the floor, MMD units
MMD_LEG = ((SKELETON["左ひざ"][1] - SKELETON["左足"][1]).length
           + (SKELETON["左足首"][1] - SKELETON["左ひざ"][1]).length)   # hip to ankle, MMD units
METRES_PER_UNIT = 0.08               # the usual MMD unit; only used when no character gives the scale


def _direction(head, tail):
    return (SKELETON[tail][1] - SKELETON[head][1]).normalized()


# Animate's controls (pose_library.controls) and the MMD bone that turns each: (MMD bone, (rest from, rest to)).
# Without a rest pair the control keeps its own rest direction (its turn is applied as is): torso, hips and chest
# point backwards on every Rigify rig, the spine, neck and head up, as MMD's do.
_BODY_MAP = {"torso": ("腰", None), "hips": ("下半身", None), "chest": ("上半身", None),
             "spine_fk": ("下半身", None), "spine_fk.001": ("上半身", None), "spine_fk.002": ("上半身2", None),
             "spine_fk.003": ("上半身2", None), "neck": ("首", None), "head": ("頭", None)}
_LIMB_MAP = {"shoulder": ("肩", ("肩", "腕")), "upper_arm_fk": ("腕", ("腕", "ひじ")),
             "forearm_fk": ("ひじ", ("ひじ", "手首")), "hand_fk": ("手首", ("手首", "中指１")),
             "thigh_fk": ("足", ("足", "ひざ")), "shin_fk": ("ひざ", ("ひざ", "足首")),
             "foot_fk": ("足首", ("足首", "つま先"))}
_FINGERS = (("thumb", "親指", "０１２"), ("f_index", "人指", "１２３"), ("f_middle", "中指", "１２３"),
            ("f_ring", "薬指", "１２３"), ("f_pinky", "小指", "１２３"))


def control_map():
    """{control name: (MMD bone, rest direction in Blender axes or None)} for every control a VMD can turn."""
    out = {name: (bone, None) for name, (bone, _pair) in _BODY_MAP.items()}
    for prefix, suffix, _sign in SIDES:
        for base, (bone, (head, tail)) in _LIMB_MAP.items():
            out[base + suffix] = (prefix + bone, _direction(prefix + head, prefix + tail))
        for finger, mmd, digits in _FINGERS:
            for index, digit in enumerate(digits):
                bone = prefix + mmd + digit
                if index < 2:
                    rest = _direction(bone, prefix + mmd + digits[index + 1])
                else:
                    rest = _direction(prefix + mmd + digits[index - 1], bone)
                out["%s.%02d%s" % (finger, index + 1, suffix)] = (bone, rest)
    return out


_HALF_DIGITS = str.maketrans("0123456789", "０１２３４５６７８９")
_FINGER_NAME = re.compile(r"^([左右])(親指|人指|中指|薬指|小指)([0-9０-９])$")


def bone_name(name):
    """A VMD bone name as the skeleton spells it: half-width IK and finger digits written full width, and the
    full-width 上半身２ in half width (motion files use both)."""
    name = name.replace("IK", "ＩＫ").replace("上半身２", "上半身2")
    match = _FINGER_NAME.match(name)
    if match:
        name = match.group(1) + match.group(2) + match.group(3).translate(_HALF_DIGITS)
    return name


# ---------------------------------------------------------------- posing MMD's skeleton
class MMDPose:
    """MMD's skeleton posed by a motion at a (fractional) VMD frame: world turns and heads in Blender axes, MMD
    units. Legs with an IK track that is on at that frame are solved from 足ＩＫ / つま先ＩＫ."""

    def __init__(self, motion):
        self.tracks = {}
        for name, keys in motion.bones.items():
            canonical = bone_name(name)
            if canonical in SKELETON and keys and canonical not in self.tracks:
                self.tracks[canonical] = keys
        self.properties = motion.properties
        self.ik_names = {}
        for prefix, _suffix, _sign in SIDES:
            # the names the property keys use for this leg's IK bones (either spelling)
            names = {bone_name(n): n for key in motion.properties for n in key.ik}
            self.ik_names[prefix] = (names.get(prefix + "足ＩＫ", prefix + "足ＩＫ"),
                                     names.get(prefix + "つま先ＩＫ", prefix + "つま先ＩＫ"))
        self.leg_ik = {prefix: (prefix + "足ＩＫ") in self.tracks for prefix, _s, _g in SIDES}

    def used(self):
        """The skeleton bones the motion keys."""
        return sorted(self.tracks)

    def local(self, name, frame):
        keys = self.tracks.get(name)
        if keys is None:
            return Vector(), Quaternion()
        location, rotation = vmd_format.bone_at(keys, frame)
        return to_blender(location), rotation_to_blender(rotation)

    def at(self, frame):
        """({bone: world turn}, {bone: world head}) at a VMD frame."""
        turns, heads, locals_ = {}, {}, {}
        for name, (parent, head, cancel) in SKELETON.items():
            location, rotation = self.local(name, frame)
            locals_[name] = rotation
            if cancel is not None:
                location, rotation = Vector(), locals_[cancel].inverted()
            if parent is None:
                turns[name] = rotation
                heads[name] = head + location
                continue
            parent_turn = turns[parent]
            turns[name] = parent_turn @ rotation
            heads[name] = heads[parent] + parent_turn @ (head - SKELETON[parent][1] + location)
        for prefix, _suffix, _sign in SIDES:
            foot_name, toe_name = self.ik_names[prefix]
            if self.leg_ik[prefix] and vmd_format.ik_enabled(self.properties, foot_name, frame):
                toe_on = vmd_format.ik_enabled(self.properties, toe_name, frame)
                self._solve_leg(prefix, turns, heads, locals_, toe_on)
        return turns, heads

    def _solve_leg(self, prefix, turns, heads, locals_, toe_on):
        """MMD's leg IK, worked out directly: the knee is a hinge on its own X axis that bends the shin back
        (MMD's 0.5-180 deg limit); the thigh turns the least from its keyed (FK) turn to reach the ankle target,
        like MMD's iterative solver starting from the keys; the ankle then turns the least to aim the toe at the
        toe target."""
        hip, knee, ankle, toe = (prefix + n for n in ("足", "ひざ", "足首", "つま先"))
        rest_hip, rest_knee, rest_ankle, rest_toe = (SKELETON[n][1] for n in (hip, knee, ankle, toe))
        thigh_vec, shin_vec, foot_vec = rest_knee - rest_hip, rest_ankle - rest_knee, rest_toe - rest_ankle
        start = heads[hip]
        target = heads[prefix + "足ＩＫ"]
        wanted = (target - start).length

        def reach(angle):
            return (thigh_vec + Quaternion((1.0, 0.0, 0.0), angle) @ shin_vec).length

        low, high = KNEE_MIN, math.pi - KNEE_MIN
        if wanted >= reach(low):
            angle = low
        elif wanted <= reach(high):
            angle = high
        else:
            for _ in range(48):
                middle = 0.5 * (low + high)
                if reach(middle) > wanted:
                    low = middle
                else:
                    high = middle
            angle = 0.5 * (low + high)
        bend = Quaternion((1.0, 0.0, 0.0), angle)
        thigh_fk = turns[SKELETON[hip][0]] @ locals_[hip]
        now = thigh_fk @ (thigh_vec + bend @ shin_vec)
        goal = target - start
        thigh = (now.rotation_difference(goal) @ thigh_fk) if now.length > 1e-9 and goal.length > 1e-9 else thigh_fk
        shin = thigh @ bend
        ankle_head = start + thigh @ (thigh_vec + bend @ shin_vec)
        foot = shin @ locals_[ankle]
        if toe_on:
            aim, goal = foot @ foot_vec, heads[prefix + "つま先ＩＫ"] - ankle_head
            if aim.length > 1e-9 and goal.length > 1e-9:
                foot = aim.rotation_difference(goal) @ foot
        turns[hip], turns[knee], turns[ankle] = thigh, shin, foot
        heads[knee] = start + thigh @ thigh_vec
        heads[ankle] = ankle_head
        heads[toe] = ankle_head + foot @ foot_vec


# ---------------------------------------------------------------- face: MMD's morph names
# MMD morph names that mean what a name Copy Motion's face matching knows means (copy_motion.face_map through
# lipsync.VOWEL_KEYS / OPEN_KEYS, mouth_shapes.EXPRESSIONS and the Q-16 controls): name -> ((known name, share),).
# ウィンク is MMD's smiling wink and ウィンク２ the plain one: both close that eye. 真面目 (serious) is a light frown.
MORPH_ALIASES = character_profile.MMD_MORPH_ALIASES
_SIDE_SUFFIX = re.compile(r"^(.+?)([左右])$")
_NUMBER_SUFFIX = re.compile(r"^(.+?)[0-9０-９]+$")
_known = []


def known_morphs():
    """Every face key name Copy Motion's matching recognises on its own (no bpy data)."""
    if not _known:
        names = set(lipsync.OPEN_KEYS)
        for candidates in lipsync.VOWEL_KEYS.values():
            names.update(candidates)
        for _id, _text, _tip, choices in mouth_shapes.EXPRESSIONS:
            for choice in choices:
                names.update(choice)
        for control in character_profile.FACE_CONTROLS:
            for sets in control[4].values():
                for candidates in sets:
                    names.update(candidates)
        for candidates in copy_motion.BLINKS.values():
            names.update(candidates)
        _known.append(frozenset(names))
    return _known[0]


def morph_meaning(name, _depth=0):
    """((known name, share), ...) a VMD morph stands for, or () when nothing known matches it. Tried in order: the
    name itself, MORPH_ALIASES, then without a trailing number (い1 is い) or side (口角上げ左 is half of 口角上げ)."""
    known = known_morphs()
    if name in known:
        return ((name, 1.0),)
    if name in MORPH_ALIASES:
        return MORPH_ALIASES[name]
    if _depth > 1:
        return ()
    match = _NUMBER_SUFFIX.match(name)
    if match and morph_meaning(match.group(1), _depth + 1):
        return morph_meaning(match.group(1), _depth + 1)
    match = _SIDE_SUFFIX.match(name)
    if match:
        base = morph_meaning(match.group(1), _depth + 1)
        return tuple((known_name, share * 0.5) for known_name, share in base)
    return ()


def animated_morphs(motion):
    """The VMD's morphs whose weight passes ANIMATED somewhere, sorted."""
    return sorted(name for name, keys in motion.morphs.items() if keys and max(abs(k.weight) for k in keys) > ANIMATED)


def face_plan(motion, target_names):
    """What the VMD's face does on a character with these face keys: {"animated": [...], "mapped": [...],
    "unmapped": [...], "meanings": {VMD morph: ((known name, share), ...)}, "share": mapped / animated}. A morph
    counts as mapped when one of its meanings finds a key of the character (copy_motion.face_map). No bpy data."""
    animated = animated_morphs(motion)
    meanings = {name: morph_meaning(name) for name in animated}
    known = sorted({known_name for pairs in meanings.values() for known_name, _share in pairs})
    mapping, _unmatched = copy_motion.face_map(known, list(target_names), known)
    mapped = [name for name in animated if any(known_name in mapping for known_name, _s in meanings[name])]
    unmapped = [name for name in animated if name not in mapped]
    share = len(mapped) / len(animated) if animated else 1.0
    return {"animated": animated, "mapped": mapped, "unmapped": unmapped, "meanings": meanings, "share": share,
            "known": known}


# ---------------------------------------------------------------- the library item
def item_frames(motion, fps):
    """VMD frame positions of every scene frame the motion covers, at `fps`: 0, 30/fps, ... up to its last key."""
    last = motion.last_frame(("bones", "morphs"))
    count = int(math.floor(last * fps / vmd_format.VMD_FPS + 1e-6)) + 1
    return [index * vmd_format.VMD_FPS / fps for index in range(count)]


def _own_rest(rig, name):
    entry = pose_library.controls(rig).get(name)
    if entry is None:
        return None
    return (entry.source.bone.matrix_local.to_3x3() @ pose_library._Y).normalized()


def _compatible(previous, turn):
    if previous is not None and previous.dot(turn) < 0.0:
        return -turn
    return turn


def build_item(rig, motion, fps, name="VMD", face_names=None):
    """A library motion item (library_store) of the VMD's body and face for `rig`, one entry per scene frame at
    `fps`. Returns (item, facts): facts {"controls", "used", "unused", "face": face_plan(...) or None,
    "frames"}. Raises store.LibraryError when the VMD turns nothing this character has."""
    known = pose_library.controls(rig)
    controls = {name_: entry for name_, entry in control_map().items() if name_ in known}
    pose = MMDPose(motion)
    keyed = set(pose.used())
    body_bones = {bone for bone, _rest in controls.values()}
    if not keyed & (body_bones | {"センター", "グルーブ", "腰", "全ての親"} | {p + "足ＩＫ" for p, _s, _g in SIDES}):
        raise store.LibraryError("The VMD file turns no bone this character has (is it a camera or a face "
                                 "motion?)")
    rest = {}
    for control, (_bone, direction) in controls.items():
        own = _own_rest(rig, control)
        rest[control] = [round(v, 6) for v in (direction if direction is not None else own)]
    positions = item_frames(motion, fps)
    pivot_rest = (SKELETON["左足"][1] + SKELETON["右足"][1]) / 2.0
    root_rest = SKELETON["全ての親"][1]
    frames, offsets, rows = [], [], []
    previous = {}
    root_moves = False
    waist = SKELETON["腰"][1]
    poses = []
    for position in positions:
        turns, heads = pose.at(position)
        poses.append((turns, heads))
        # The library's turns and hip offsets are seen from the root (pose_library.capture_reader): 全ての親 is
        # the root's own move ("move" below), so it is taken out of every other bone here.
        root_turn = _compatible(previous.get("__root__"), turns["全ての親"])
        previous["__root__"] = root_turn
        undo = root_turn.inverted()
        frame = {}
        for control, (bone, _direction_) in controls.items():
            turn = _compatible(previous.get(control), (undo @ turns[bone]).normalized())
            previous[control] = turn
            frame[control] = [round(v, 6) for v in turn]
        frames.append(frame)
        pivot = heads["腰"] + turns["腰"] @ (pivot_rest - waist)
        seen = undo @ (pivot - heads["全ての親"]) + root_rest
        offsets.append([round(v, 6) for v in ((seen - pivot_rest) / MMD_HIP_HEIGHT)])
        shift = (heads["全ての親"] - root_rest) / MMD_HIP_HEIGHT
        rows.append([round(v, 6) for v in list(shift) + list(root_turn)])
        root_moves = root_moves or shift.length > 1e-5 or root_turn.angle > 1e-5
    item = store.new_item("motion", name, "VMD", fps, rest, frames, offsets, source="MMD")
    item["body"] = {"hip_height": MMD_HIP_HEIGHT, "leg": MMD_LEG}
    item["contacts"] = foot_contacts(poses, fps)
    item["move"] = {"object": None, "root": rows} if root_moves else None
    item["secondary"] = {}
    facts = {"controls": sorted(controls), "used": sorted(keyed), "frames": len(positions),
             "unused": unused_bones(motion), "face": None}
    if face_names is not None:
        plan = face_plan(motion, face_names)
        facts["face"] = plan
        if plan["mapped"]:
            values = {}
            for vmd_name in plan["mapped"]:
                keys = motion.morphs[vmd_name]
                series = [vmd_format.morph_at(keys, position) for position in positions]
                for known_name, share in plan["meanings"][vmd_name]:
                    total = values.setdefault(known_name, [0.0] * len(positions))
                    for index, value in enumerate(series):
                        total[index] += share * value
            item["face"] = {"names": sorted(values),
                            "values": {key: [round(min(1.0, max(0.0, v)), 4) for v in series]
                                       for key, series in values.items()}}
    return item, facts


# Where MMD's sole touches the floor, in the ankle's (足首) frame at rest: the heel just behind the ankle and the
# ball 70 % of the way to the toe tip, both on the floor (MMD's feet stand on y = 0).
_HEEL_BACK = 0.1   # MMD units behind the ankle (about 8 mm)
_BALL_SHARE = 0.7


def _sole_offsets(prefix):
    ankle, toe = SKELETON[prefix + "足首"][1], SKELETON[prefix + "つま先"][1]
    heel = Vector((ankle.x, ankle.y + _HEEL_BACK, 0.0))
    ball = ankle + (toe - ankle) * _BALL_SHARE
    ball.z = 0.0
    return heel - ankle, ball - ankle


def foot_contacts(poses, fps):
    """The library item's "contacts" (schema 1, pose_library.contact_signals' rule) read off MMD's skeleton: per
    foot the weight (0..1) of the heel and of the ball being planted on every item frame, from their height over
    the floor and their sideways speed in MMD hip heights. With them the paste holds the character's feet where
    the dance plants them (instead of guessing from the character's own FK result). No hands: MMD's skeleton has
    no hip surface to rest a palm on. `poses`: MMDPose.at() of every item frame."""
    import numpy as np
    sides = {suffix: _sole_offsets(prefix) for prefix, suffix, _sign in SIDES}
    spots = {suffix: {"heel": [], "ball": []} for suffix in sides}
    for turns, heads in poses:
        for prefix, suffix, _sign in SIDES:
            heel, ball = sides[suffix]
            ankle = prefix + "足首"
            spots[suffix]["heel"].append(tuple(heads[ankle] + turns[ankle] @ heel))
            spots[suffix]["ball"].append(tuple(heads[ankle] + turns[ankle] @ ball))
    lowest = min(point[2] for parts in spots.values() for series in parts.values() for point in series)
    floor = min(0.0, lowest)
    feet = {}
    for suffix, parts in spots.items():
        feet[suffix] = {}
        for part, series in parts.items():
            points = np.array(series, dtype=np.float64)
            weight = (pose_library._ramp((points[:, 2] - floor) / MMD_HIP_HEIGHT, pose_library.FOOT_LOW,
                                         pose_library.FOOT_HIGH)
                      * pose_library._ramp(pose_library._speeds(points, fps) / MMD_HIP_HEIGHT,
                                           pose_library.FOOT_SLOW, pose_library.FOOT_FAST))
            feet[suffix][part] = [round(float(value), 3) for value in weight]
    return {"schema": 1, "feet": feet, "hands": {}}


def unused_bones(motion):
    """VMD bones with real motion (two keys or more that differ) that no Animate control takes, sorted: hair,
    skirt and accessory bones of the model the motion was made on, the eyes (両目), the twist-free helpers."""
    out = []
    for name, keys in motion.bones.items():
        if len(keys) < 2 or bone_name(name) in SKELETON:
            continue
        first = keys[0]
        if any(k.location != first.location or k.rotation != first.rotation for k in keys[1:]):
            out.append(name)
    return sorted(out)


def leg_scale(rig):
    """Metres (rig units) per MMD unit for this character: its leg against MMD's (the scale the body moves by)."""
    legs = pose_library.leg_length(rig)
    return legs / MMD_LEG if legs else METRES_PER_UNIT


# ---------------------------------------------------------------- record
def _load(owner, key):
    text = owner.get(key)
    if not text:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        activity.log(bpy.context, activity.WARNING, "Animate's VMD note %s on %s could not be read; it is treated "
                     "as missing" % (key, owner.name))
        return None
    return value if isinstance(value, dict) else None


def record(rig):
    """The rig's VMD record {"schema", "imports": [...]}, or None when nothing was imported."""
    data = _load(rig, RECORD) if rig is not None else None
    return data if data and data.get("imports") else None


def has_motion(rig):
    return rig is not None and record(rig) is not None and any(o.feature == FEATURE for o in keyops.owned(rig))


def _remember(rig, entry):
    data = record(rig) or {"schema": SCHEMA, "imports": []}
    data["imports"].append(entry)
    rig[RECORD] = json.dumps(data, ensure_ascii=False)


def what_clear_does(rig):
    """(keys removed, keys that come back) for Clear VMD Motion's question (keyops.preview_clear changes nothing)."""
    preview = keyops.preview_clear(rig, FEATURE)
    return preview.removed, preview.restored


def clear_motion(context, rig):
    """Take every key Import VMD Motion wrote on the rig out (keyops), give back the frame range it lengthened, and
    forget the record. Returns keyops.Cleared."""
    data = record(rig) or {"imports": []}
    cleared = keyops.clear_owned(rig, FEATURE)
    scene = context.scene
    for entry in reversed(data["imports"]):
        made = entry.get("frame_end_set")
        if made is not None and scene.frame_end == made and entry.get("frame_end_before") is not None:
            scene.frame_end = int(entry["frame_end_before"])
    if RECORD in rig:
        del rig[RECORD]
    rig.update_tag()
    return cleared


# ---------------------------------------------------------------- the motion job
def import_job(context, rig, path, start=None, face=True, hair=True):
    """A job that puts the VMD body (and face) motion in `path` on `rig` from frame `start` (default: the scene's
    first frame). Raises vmd_format.VMDError / store.LibraryError now when the file cannot be used."""
    scene = context.scene
    motion = vmd_format.read(path)
    if motion.is_camera():
        raise store.LibraryError("%s is a camera motion: use Import VMD Camera" % os.path.basename(path))
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start if start is None else int(start)
    targets = None
    if face and motion.morphs:
        targets = face_sliders.names(rig) if face_sliders.is_set_up(rig) else list(
            face_sliders.face_keys(scene, rig))
    title = os.path.splitext(os.path.basename(path))[0]
    item, facts = build_item(rig, motion, fps, title, targets)
    face_on = bool(face and item.get("face"))
    end = start + facts["frames"] - 1

    def commit(ctx, done):
        ctx_scene = ctx.scene
        entry = {"file": os.path.basename(path), "path": path, "start": start, "end": end, "fps": fps,
                 "scale": round(leg_scale(rig), 6), "bones": facts["used"], "unused": facts["unused"][:40],
                 "frame_end_before": None, "frame_end_set": None}
        plan = facts["face"]
        if plan is not None:
            entry["face"] = {"animated": len(plan["animated"]), "mapped": len(plan["mapped"]),
                             "unmapped": plan["unmapped"]}
        if end > ctx_scene.frame_end:
            entry["frame_end_before"], entry["frame_end_set"] = ctx_scene.frame_end, end
            ctx_scene.frame_end = end
        _remember(rig, entry)
        for line in report_lines(entry):
            activity.log(ctx, line[0], line[1])

    return copy_motion.apply_job(context, rig, item, start, part="WHOLE", ease=0, body=True, face=face_on,
                                 move=True, hair=hair, label="VMD %s" % title, name="Import VMD Motion",
                                 limbs="IK", feature=FEATURE, commit_extra=commit, ik_limbs=("leg",))


def report_lines(entry):
    """[(level, text)] for Activity after an import: what came across and what did not."""
    lines = []
    face = entry.get("face")
    if face is not None and face["animated"]:
        text = "VMD face: %d of %d morphs on this character" % (face["mapped"], face["animated"])
        if face["unmapped"]:
            text += " (no match: %s)" % ", ".join(face["unmapped"][:6])
        lines.append((activity.INFO if not face["unmapped"] else activity.WARNING, text))
    if entry.get("unused"):
        names = entry["unused"]
        lines.append((activity.INFO, "VMD bones not used (hair, skirt and props of the model it was made on, the "
                      "eyes): %d, e.g. %s" % (len(names), ", ".join(names[:4]))))
    if entry.get("frame_end_set") is not None:
        lines.append((activity.INFO, "The scene now ends at frame %d (it ended at %d), so the whole dance plays"
                      % (entry["frame_end_set"], entry["frame_end_before"])))
    return lines


# ---------------------------------------------------------------- camera
def is_vmd_camera(obj):
    return obj is not None and obj.type == "CAMERA" and CAMERA_KEY in obj


def vmd_camera(scene):
    """The scene's VMD camera when the scene films through it, else None."""
    camera = scene.camera
    return camera if is_vmd_camera(camera) else None


def camera_record(camera):
    return _load(camera, CAMERA_KEY) if camera is not None else None


def camera_matrix(key_values, scale):
    """World matrix (in MMD's world, metres) of the camera of one evaluated MMD camera key: the target point, turned
    by MMD's rotation (Blender YXZ order on (rx, rz, ry), as MMD Tools sets its camera empty), the camera `distance`
    behind it, looking along +Y of the turned frame."""
    distance, location, rotation, _fov, _perspective = key_values
    target = to_blender(location) * scale
    turn = Euler((rotation[0], rotation[2], rotation[1]), "YXZ").to_matrix().to_4x4()
    back = Matrix.Translation((0.0, distance * scale, 0.0)) @ Euler((math.radians(90.0), 0.0, 0.0)).to_matrix().to_4x4()
    return Matrix.Translation(target) @ turn @ back


def lens_for(fov_degrees):
    """The focal length (mm) of a vertical view angle with the vertical sensor SENSOR_HEIGHT."""
    angle = max(1e-3, min(math.radians(179.0), math.radians(fov_degrees)))
    return SENSOR_HEIGHT / 2.0 / math.tan(angle / 2.0)


def _camera_scale(scene, rig):
    """(metres per MMD unit, where it came from) for the camera: the VMD motion's own on this character, else the
    character's leg against MMD's, else the usual 0.08 m."""
    data = record(rig) if rig is not None else None
    if data:
        return float(data["imports"][-1]["scale"]), "the VMD motion on %s" % character.display_name(rig)
    if rig is not None:
        return leg_scale(rig), "%s's legs" % character.display_name(rig)
    return METRES_PER_UNIT, "MMD's usual unit"


def _placement(scene, rig, frame):
    """Where MMD's world origin goes: where the character stands at `frame` (the rig object and its root)."""
    if rig is None:
        return Matrix.Identity(4)
    current, subframe = scene.frame_current, scene.frame_subframe
    scene.frame_set(frame)
    placed = pose_library._placement(rig).copy()
    scene.frame_set(current, subframe=subframe)
    loc, rot, _scale = placed.decompose()
    return Matrix.LocRotScale(loc, rot, None)


def import_camera(context, path, rig=None, start=None):
    """Make the VMD camera of `path` and film the scene through it. Returns (camera, message). Raises
    vmd_format.VMDError, or ValueError when the file holds no camera keys."""
    scene = context.scene
    motion = vmd_format.read(path)
    if not motion.camera:
        raise ValueError("%s holds no camera keys (is it a dance motion? Use Import VMD Motion)"
                         % os.path.basename(path))
    data = record(rig) if rig is not None else None
    if start is None:
        start = int(data["imports"][-1]["start"]) if data else scene.frame_start
    fps = scene.render.fps / scene.render.fps_base
    scale, scale_from = _camera_scale(scene, rig)
    place = _placement(scene, rig, start)
    last = motion.last_frame(("camera",))
    count = int(math.floor(last * fps / vmd_format.VMD_FPS + 1e-6)) + 1
    frames, matrices, lenses, flat = [], [], [], 0
    for index in range(count):
        values = vmd_format.camera_at(motion.camera, index * vmd_format.VMD_FPS / fps)
        frames.append(float(start + index))
        matrices.append(place @ camera_matrix(values, scale))
        lenses.append(lens_for(values[3]))
        flat += 0 if values[4] else 1
    clear_camera(context, quiet=True)
    data_block = bpy.data.cameras.new(CAMERA_NAME)
    data_block.sensor_fit = "VERTICAL"
    data_block.sensor_height = SENSOR_HEIGHT
    data_block.lens_unit = "MILLIMETERS"
    data_block.clip_start = 0.05
    data_block.clip_end = max(500.0 * scale, 100.0)
    camera = bpy.data.objects.new(CAMERA_NAME, data_block)
    scene.collection.objects.link(camera)
    camera.rotation_mode = "XYZ"
    locations, eulers, previous = [], [], None
    for matrix in matrices:
        euler = matrix.to_euler("XYZ", previous) if previous is not None else matrix.to_euler("XYZ")
        previous = euler
        locations.append(matrix.translation.copy())
        eulers.append(euler)
    with keyops.Writer(camera, CAMERA_FEATURE) as keys:
        for axis in range(3):
            keys.keys("location", axis, frames, [loc[axis] for loc in locations], group="Object Transforms",
                      interpolation="LINEAR")
            keys.keys("rotation_euler", axis, frames, [e[axis] for e in eulers], group="Object Transforms",
                      interpolation="LINEAR")
    with keyops.Writer(data_block, CAMERA_FEATURE) as keys:
        keys.keys("lens", 0, frames, lenses, interpolation="LINEAR")
    before = scene.camera.name if scene.camera is not None else ""
    scene[SCENE_CAMERA_KEY] = before
    scene.camera = camera
    camera.matrix_world = matrices[0]
    data_block.lens = lenses[0]
    note = {"schema": SCHEMA, "file": os.path.basename(path), "path": path, "start": int(start),
            "end": int(start + count - 1), "fps": fps, "scale": round(scale, 6), "scale_from": scale_from,
            "character": rig.name if rig is not None else "", "orthographic_frames": flat, "safe": None}
    camera[CAMERA_KEY] = json.dumps(note, ensure_ascii=False)
    if start + count - 1 > scene.frame_end:
        note["frame_end_before"], note["frame_end_set"] = scene.frame_end, int(start + count - 1)
        scene.frame_end = int(start + count - 1)
        camera[CAMERA_KEY] = json.dumps(note, ensure_ascii=False)
    message = "VMD camera %s: frames %d-%d, %.3f m per MMD unit (%s)" % (
        note["file"], note["start"], note["end"], scale, scale_from)
    if flat:
        message += "; %d frames are orthographic in MMD and stay perspective here" % flat
    return camera, message


def clear_camera(context, quiet=False):
    """Remove every VMD camera Animate made and film through the camera the scene had before. Returns the number
    of cameras removed."""
    scene = context.scene
    cameras = [obj for obj in bpy.data.objects if is_vmd_camera(obj)]
    if not cameras:
        return 0
    before = scene.get(SCENE_CAMERA_KEY, "")
    for camera in cameras:
        note = camera_record(camera) or {}
        made = note.get("frame_end_set")
        if made is not None and scene.frame_end == made and note.get("frame_end_before") is not None:
            scene.frame_end = int(note["frame_end_before"])
        data_block = camera.data
        actions = [ad.action for ad in (camera.animation_data, data_block.animation_data)
                   if ad is not None and ad.action is not None]
        bpy.data.objects.remove(camera)
        if data_block.users == 0:
            bpy.data.cameras.remove(data_block)
        for action in actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
    restored = bpy.data.objects.get(before) if before else None
    if scene.camera is None or is_vmd_camera(scene.camera):
        scene.camera = restored if restored is not None and restored.type == "CAMERA" else None
    if SCENE_CAMERA_KEY in scene:
        del scene[SCENE_CAMERA_KEY]
    if not quiet:
        activity.log(context, activity.INFO, "VMD camera removed; the scene films through %s again"
                     % (scene.camera.name if scene.camera is not None else "no camera"))
    return len(cameras)


def _equivalent_lens(camera, frame, ratio):
    """The lens shorts_ready.window() needs (36 mm across the frame's longer side) for the VMD camera's vertical
    view angle at `frame` on the format `ratio`."""
    from setup_wizard.kyoushvi import camera_moves, shorts_ready
    lens = camera_moves.evaluated_lens(camera, frame)
    half_height = SENSOR_HEIGHT / 2.0 / lens
    ax, ay = shorts_ready.aspect(ratio)
    half_long = half_height if ay >= ax else half_height * ax / ay
    return 18.0 / half_long


def _outside(camera, subject, ratio):
    """(frames whose framed boxes leave the safe zone, the worst one) through the VMD camera's curves."""
    from setup_wizard.kyoushvi import camera_moves, shorts_ready
    outside, worst, worst_frame = 0, 0.0, None
    for index, frame in enumerate(subject.frames):
        frame_window = shorts_ready.window(ratio, _equivalent_lens(camera, frame, ratio))
        over = shorts_ready.overshoot(camera_moves.evaluated_matrix(camera, frame), subject.points(index),
                                      frame_window)
        if over > 1.0:
            outside += 1
        if over > worst:
            worst, worst_frame = over, frame
    return outside, worst_frame


def safe_zone(scene, camera, ratio, subject=None):
    """{"ratio", "framing", "sampled", "face_outside", "face_worst_frame", "outside", "worst_frame"}: on how many
    sampled frames the faces, and the shot's framing (`subject`, default the scene's), leave the format's safe
    zone through the VMD camera (any corner past the margins). Measured, never fixed: a dance camera crops the
    body on purpose (close-ups), so the face count is the one the panel shows."""
    from setup_wizard.kyoushvi import shorts_ready
    framing = scene.ky_shot_framing
    subject = subject if subject is not None else shorts_ready.gather(scene, framing)
    found = {"ratio": ratio, "framing": framing, "sampled": 0, "face_outside": 0, "face_worst_frame": None,
             "outside": 0, "worst_frame": None}
    if subject is None:
        return found
    faces = subject if framing == "FACE" else shorts_ready.gather(scene, "FACE", frames=list(subject.frames))
    found["sampled"] = len(subject.frames)
    found["face_outside"], found["face_worst_frame"] = _outside(camera, faces, ratio)
    found["outside"], found["worst_frame"] = _outside(camera, subject, ratio)
    return found


def shot_note(scene, camera, subject, ratio):
    """Make Shot Ready's note for a VMD camera (it never moves it): the safe-zone counts, kept on the camera."""
    found = safe_zone(scene, camera, ratio, subject)
    note = camera_record(camera) or {}
    note["safe"] = found
    camera[CAMERA_KEY] = json.dumps(note, ensure_ascii=False)
    return safe_text(found)


def safe_text(found):
    if not found or not found.get("sampled"):
        return "VMD camera kept as its maker made it"
    text = "VMD camera kept as its maker made it; "
    if not found["face_outside"]:
        text += "the face stays inside the %s safe zone on every frame" % found["ratio"]
    else:
        text += "the face leaves the %s safe zone on %d of %d frames (worst at frame %d)" % (
            found["ratio"], found["face_outside"], found["sampled"], found["face_worst_frame"])
    if found.get("framing") != "FACE" and found["outside"]:
        text += "; the %s framing on %d" % (found["framing"].lower(), found["outside"])
    return text + ", not changed"


# ---------------------------------------------------------------- operators
def _poll_job(cls, context):
    if jobs.would_refuse():
        cls.poll_message_set(jobs.busy_text())
        return False
    return True


class KYOUSHVI_OT_ImportVMD(Operator, ImportHelper):
    bl_idname = "kyoushvi.import_vmd"
    bl_label = "Import VMD Motion"
    bl_description = ("Beta. Pick a MikuMikuDance motion (.vmd): the dance plays on this character from the start "
                      "frame, body and face, matched to its own proportions (feet stay planted, arms and legs end "
                      "in IK). What the character did in those frames is set aside and comes back with Clear VMD "
                      "Motion. Runs with progress below; Esc stops it and changes nothing")
    bl_options = {"REGISTER"}   # the job pushes its own undo step when it is done (jobs.py)

    filename_ext = ".vmd"
    filter_glob: StringProperty(default="*.vmd", options={"HIDDEN"})
    start_frame: IntProperty(name="Start Frame", default=1, min=-100000, max=100000,
                             description="The scene frame the motion's first frame lands on")
    use_face: BoolProperty(name="Face", default=True,
                           description="Also put the motion's face (blinks, mouth, brows) on the face sliders")
    use_hair: BoolProperty(name="Hair & cloth again", default=True,
                           description="Bake the character's hair, cloth and chest again over the dance")

    @classmethod
    def poll(cls, context):
        if character.current(context) is None:
            cls.poll_message_set(character.why_none(context) or "Set up a character first (Character tab)")
            return False
        return _poll_job(cls, context)

    def invoke(self, context, event):
        self.start_frame = context.scene.frame_start
        return ImportHelper.invoke(self, context, event)

    def draw(self, _context):
        layout = self.layout
        layout.prop(self, "start_frame")
        layout.prop(self, "use_face")
        layout.prop(self, "use_hair")

    def execute(self, context):
        rig = character.current(context)
        if not self.filepath or not os.path.isfile(self.filepath):
            self.report({"ERROR"}, "Choose an existing .vmd file")
            return {"CANCELLED"}
        try:
            job = import_job(bpy.context, rig, self.filepath, self.start_frame, self.use_face, self.use_hair)
        except (vmd_format.VMDError, store.LibraryError, OSError) as error:
            self.report({"ERROR"}, "%s: %s" % (os.path.basename(self.filepath), error))
            return {"CANCELLED"}
        return jobs.start(context, job, operator=self)


class KYOUSHVI_OT_ClearVMD(Operator):
    bl_idname = "kyoushvi.clear_vmd"
    bl_label = "Clear VMD Motion"
    bl_description = ("Remove the VMD motion from this character: every key Import VMD Motion wrote goes, and the "
                      "keys it set aside (yours, Walk, Copy Motion...) come back exactly")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.current(context)
        if rig is None or record(rig) is None:
            cls.poll_message_set("This character has no VMD motion")
            return False
        return _poll_job(cls, context)

    def invoke(self, context, event):
        removed, back = what_clear_does(character.current(context))
        if not removed:
            return self.execute(context)
        message = "%d VMD keyframes go." % removed + (" %d keyframes come back." % back if back else "")
        return context.window_manager.invoke_confirm(self, event, title="Clear VMD Motion?", message=message,
                                                     confirm_text="Clear VMD Motion")

    @character.transaction
    def execute(self, context):
        rig = character.current(context)
        cleared = clear_motion(context, rig)
        from setup_wizard.kyoushvi import secondary
        secondary.refresh_after_clear(context, rig, "VMD motion")
        context.scene.frame_set(context.scene.frame_current)
        activity.log(context, activity.INFO, "VMD motion cleared: %d keys removed, %d came back · Ctrl+Z"
                     % (cleared.removed, cleared.restored))
        self.report({"INFO"}, "VMD motion cleared: %d keys removed" % cleared.removed)
        return {"FINISHED"}


class KYOUSHVI_OT_ImportVMDCamera(Operator, ImportHelper):
    bl_idname = "kyoushvi.import_vmd_camera"
    bl_label = "Import VMD Camera"
    bl_description = ("Beta. Pick a MikuMikuDance camera motion (Camera.vmd): a new camera follows it, at the "
                      "character's scale and where it stands, and the shot films through it. Animate never moves "
                      "it: Make Shot Ready only sets the video size and says which frames leave the safe zone. "
                      "Your other cameras are not touched")
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".vmd"
    filter_glob: StringProperty(default="*.vmd", options={"HIDDEN"})

    def execute(self, context):
        if not self.filepath or not os.path.isfile(self.filepath):
            self.report({"ERROR"}, "Choose an existing .vmd file")
            return {"CANCELLED"}
        try:
            camera, message = import_camera(context, self.filepath, character.current(context))
        except (vmd_format.VMDError, ValueError, OSError) as error:
            self.report({"ERROR"}, "%s: %s" % (os.path.basename(self.filepath), error))
            return {"CANCELLED"}
        from setup_wizard.kyoushvi import shorts_ready
        subject = shorts_ready.gather(context.scene, context.scene.ky_shot_framing)
        if subject is not None:
            message += ". " + shot_note(context.scene, camera, subject, context.scene.ky_shot_format)
        activity.log(context, activity.INFO, message + " · Ctrl+Z")
        self.report({"INFO"}, message)
        return {"FINISHED"}


class KYOUSHVI_OT_ClearVMDCamera(Operator):
    bl_idname = "kyoushvi.clear_vmd_camera"
    bl_label = "Clear VMD Camera"
    bl_description = "Remove the VMD camera; the scene films through the camera it had before"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if not any(is_vmd_camera(obj) for obj in context.scene.objects):
            cls.poll_message_set("There is no VMD camera")
            return False
        return True

    def execute(self, context):
        removed = clear_camera(context)
        self.report({"INFO"}, "VMD camera removed" if removed else "There is no VMD camera")
        return {"FINISHED"}


# ---------------------------------------------------------------- panel
def status_text(rig):
    """One line for the panel: the last VMD on the character, or ""."""
    data = record(rig)
    if not data:
        return ""
    entry = data["imports"][-1]
    text = "%s, frames %d-%d" % (entry["file"], entry["start"], entry["end"])
    face = entry.get("face")
    if face and face["animated"]:
        text += ", face %d/%d" % (face["mapped"], face["animated"])
    return text


def draw_motion_import(layout, context):
    """The VMD box (Beta): import / clear the motion of the current character, import / clear the VMD camera.
    Drawn by the panel that hosts it (see the lane handoff: one line in the Motion section)."""
    scene = context.scene
    rig = character.current(context)
    box = layout.box()
    head = box.row(align=True)
    head.label(text="MMD dance (VMD) · Beta", icon="ACTION")
    row = box.row(align=True)
    row.operator(KYOUSHVI_OT_ImportVMD.bl_idname, text="Import VMD Motion...", icon="IMPORT")
    text = status_text(rig) if rig is not None else ""
    if text:
        row.operator(KYOUSHVI_OT_ClearVMD.bl_idname, text="", icon="X")
        activity.draw_wrapped(box, context, "CHECKMARK", text, max_lines=2)
    row = box.row(align=True)
    row.operator(KYOUSHVI_OT_ImportVMDCamera.bl_idname, text="Import VMD Camera...", icon="OUTLINER_OB_CAMERA")
    cameras = [obj for obj in scene.objects if is_vmd_camera(obj)]
    if cameras:
        row.operator(KYOUSHVI_OT_ClearVMDCamera.bl_idname, text="", icon="X")
        note = camera_record(cameras[0]) or {}
        line = "%s films the shot" % cameras[0].name if scene.camera in cameras else "%s (not the scene camera)" % (
            cameras[0].name)
        activity.draw_wrapped(box, context, "INFO", line + ("; " + safe_text(note["safe"]) if note.get("safe")
                                                            else ""), max_lines=3)


_CLASSES = (KYOUSHVI_OT_ImportVMD, KYOUSHVI_OT_ClearVMD, KYOUSHVI_OT_ImportVMDCamera, KYOUSHVI_OT_ClearVMDCamera)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
