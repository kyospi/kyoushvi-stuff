# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The lower jaw, teeth and tongue follow the lipsync mouth (R2.5). No operators here; lipsync.py calls it.

Kyoushvi saw the lips sing while the teeth stayed still. What moves the lower jaw differs per model; checked
on the seven test characters (17 Nov 2026):
- Endfield and AKE PMX models carry a face rig: a mouth control bone ("Mouth-Shape-Control") drives, through
  Action constraints, the jaw, chin, lower teeth and tongue bones. Their A key alone moves the lower teeth
  less than half as far as the lower lip. -> the control is keyed.
- NTE (jawOpen_a ...) and WuWa (A I U E O) mouth keys already move the lower teeth with the lips (NTE: the
  teeth bone's vertices exactly as far; WuWa: the inside of the mouth about 85 % as far). -> nothing to add.
Looked for in this order; the first that works is used, and the lipsync report names it:
1. "control": a face rig mouth control (an Action constraint whose target bone and action name say mouth /
   jaw and open / up-down), moved towards the end that lowers the jaw the most (measured, not guessed);
2. "jaw": a plain jaw bone (jaw, DEF-jaw, jaw_master, 顎 ...) rotated about its own X axis, the way that
   lowers the mouth;
3. "shape": teeth or tongue shape keys meant for opening (lower teeth, teeth open, 舌下 ...);
4. "keys": nothing to add, the mouth shape keys already move the lower teeth (measured);
5. "none": nothing found (only the lips move).
How far: the mouth opening x how open the vowel is (A most, I and U least) x Jaw Follow.
"""
import math
import re

import numpy as np
from mathutils import Quaternion, Vector

from setup_wizard.kyoushvi import anim_utils, face_sliders
from setup_wizard.kyoushvi import performance_mode as pm

# How far the jaw drops for each vowel, relative to an open A.
JAW = {"A": 1.0, "I": 0.35, "U": 0.4, "E": 0.6, "O": 0.75}
CONTROL_SHARE = 0.6        # share of a face rig control's range (towards open) used for a full A
JAW_ANGLE = math.radians(11.0)   # jaw bone rotation for a full A
NEAR = 0.08                # bones and vertices this close to the mouth (rig units, metres) are "the mouth"
MOVES = 0.0005             # a lower jaw that drops less than this did not really move
FOLLOWS = 0.4              # the lower teeth follow the mouth keys when they drop at least this share of the lip

_CONTROL = re.compile(r"mouth|jaw|口|顎|あご", re.IGNORECASE)
_OPEN_ACTION = re.compile(r"up.?down|open|jaw|開", re.IGNORECASE)
_JAW_BONE = re.compile(r"^(DEF-|ORG-|MCH-)?jaw(_master|\.\d+|_ctrl)?$|^Bone_?Jaw$|^Jaw|顎|あご", re.IGNORECASE)
_UPPER = re.compile(r"up|upper|top|上", re.IGNORECASE)
_TEETH = re.compile(r"teeth|tooth|歯|牙|tongue|舌|yachi", re.IGNORECASE)
_LOWER = re.compile(r"open|down|dn|lower|_lo\b|_lo_|bottom|下", re.IGNORECASE)


def _channel_path(bone, channel):
    """('location', index) for an Action constraint channel like LOCATION_Z."""
    return 'pose.bones["%s"].location' % bone.replace('"', '\\"'), "XYZ".index(channel[-1])


def _mouth_centre(scene, rig, open_key):
    """The mouth in the rig's rest space: the middle of what the open key moves most, or None."""
    if not open_key:
        return None
    to_rig = rig.matrix_world.inverted()
    points = []
    for obj in pm.character_meshes(scene, [rig]):
        keys = obj.data.shape_keys
        if not keys or open_key not in keys.key_blocks:
            continue
        count = len(obj.data.vertices)
        basis, moved = np.empty(count * 3), np.empty(count * 3)
        keys.reference_key.data.foreach_get("co", basis)
        keys.key_blocks[open_key].data.foreach_get("co", moved)
        basis, moved = basis.reshape(-1, 3), moved.reshape(-1, 3)
        distance = np.linalg.norm(moved - basis, axis=1)
        if distance.max() <= 0.0:
            continue
        matrix = np.array(to_rig @ obj.matrix_world)
        chosen = basis[distance > 0.5 * distance.max()]
        points.append(chosen @ matrix[:3, :3].T + matrix[:3, 3])
    return Vector(np.concatenate(points).mean(axis=0)) if points else None


def _near_bones(rig, mouth):
    return [b.name for b in rig.data.bones
            if min((b.head_local - mouth).length, (b.tail_local - mouth).length) < NEAR]


def _drop(context, rig, names, change, undo):
    """How far (rig units) the lowest-moving of `names` goes down when `change()` is applied."""
    def heights():
        context.view_layer.update()
        pose = rig.evaluated_get(context.evaluated_depsgraph_get()).pose
        return np.array([min(pose.bones[n].head.z, pose.bones[n].tail.z) for n in names])
    if not names:
        return 0.0
    before = heights()
    change()
    try:
        after = heights()
    finally:
        undo()
        context.view_layer.update()
    return float((before - after).max())


class _ActionOff:
    """Takes the rig's action off while measuring (keys of an earlier lipsync would override the test pose)
    and puts it back with its slot."""
    def __init__(self, rig):
        self.anim = rig.animation_data
        self.action = self.anim.action if self.anim else None
        self.slot = getattr(self.anim, "action_slot", None) if self.action else None

    def __enter__(self):
        if self.action is not None:
            self.anim.action = None
        return self

    def __exit__(self, *_error):
        if self.action is not None:
            self.anim.action = self.action
            if self.slot is not None and self.anim.action_slot != self.slot:
                self.anim.action_slot = self.slot
        return False


def _controls(rig):
    """{(control bone, channel): (min, max)} of face rig mouth controls that open the mouth."""
    found = {}
    for bone in rig.pose.bones:
        for con in bone.constraints:
            if con.type != "ACTION" or con.mute or con.influence <= 0.0 or getattr(con, "use_eval_time", False):
                continue
            if con.target != rig or not con.subtarget or con.subtarget not in rig.pose.bones:
                continue
            if not con.transform_channel.startswith("LOCATION") or con.action is None:
                continue
            if _CONTROL.search(con.subtarget) and _OPEN_ACTION.search(con.action.name):
                found.setdefault((con.subtarget, con.transform_channel), (con.min, con.max))
    return found


def _try_control(context, rig, near, weighted, keyed):
    """The face rig mouth control and the end of its range that lowers the weighted bones near the mouth the
    most (the control itself and other helper bones do not count: only what moves vertices)."""
    best = None
    for (name, channel), (low, high) in _controls(rig).items():
        bone = rig.pose.bones[name]
        index = "XYZ".index(channel[-1])
        if bone.lock_location[index]:
            continue
        measured = [n for n in near if n in weighted and n != name]
        # keyed (by an earlier lipsync): the value now is some frame's opening, closed is the rest pose
        neutral = 0.0 if _channel_path(name, channel)[0] in keyed else bone.location[index]
        saved = bone.location[index]
        bone.location[index] = neutral   # measured from closed
        try:
            for end in (low, high):
                def change(value=neutral + CONTROL_SHARE * (end - neutral)):
                    bone.location[index] = value

                def undo(value=neutral):
                    bone.location[index] = value
                drop = _drop(context, rig, measured, change, undo)
                if drop > MOVES and (best is None or drop > best[0]):
                    best = (drop, name, channel, end, neutral)
        finally:
            bone.location[index] = saved
    if best is None:
        return None
    drop, name, channel, end, neutral = best
    path, index = _channel_path(name, channel)
    return {"kind": "control", "bone": name, "curves": [(path, index)], "rest": [neutral],
            "full": [CONTROL_SHARE * (end - neutral)], "drop": drop,
            "note": "face rig control '%s' (jaw, teeth and tongue)" % name}


def _try_jaw(context, rig, near, weighted):
    """A jaw bone without constraints, near the mouth, that moves weighted vertices (itself or a child),
    turned about its own X axis (a single-axis turn is the same in every rotation mode)."""
    candidates = [b for b in rig.pose.bones if _JAW_BONE.search(b.name) and not _UPPER.search(b.name)
                  and not b.constraints and b.name in near
                  and any(n in weighted for n in [b.name] + [c.name for c in b.children_recursive])]
    candidates.sort(key=lambda b: (b.bone.use_deform, b.name))   # a control (jaw_master) before a DEF bone
    for bone in candidates:
        measured = [n for n in near if n in weighted]
        path = 'pose.bones["%s"]' % bone.name.replace('"', '\\"')
        saved = (tuple(bone.rotation_quaternion), tuple(bone.rotation_euler))
        closed = ((1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0))   # measured from the rest pose (a lipsync may have
        bone.rotation_quaternion, bone.rotation_euler = closed  # left the jaw open at this frame)
        signs = []
        try:
            for sign in (1.0, -1.0):
                def change(b=bone, s=sign):
                    b.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), s * JAW_ANGLE)
                    b.rotation_euler = (s * JAW_ANGLE, 0.0, 0.0)

                def undo(b=bone, old=closed):
                    b.rotation_quaternion, b.rotation_euler = old
                signs.append((_drop(context, rig, measured, change, undo), sign))
        finally:
            bone.rotation_quaternion, bone.rotation_euler = saved
        drop, sign = max(signs)
        if drop <= MOVES:
            continue
        quaternion = bone.rotation_mode == "QUATERNION"
        if quaternion:
            curves, rest = [(path + ".rotation_quaternion", 0), (path + ".rotation_quaternion", 1)], [1.0, 0.0]
        else:
            curves, rest = [(path + ".rotation_euler", 0)], [0.0]
        return {"kind": "jaw", "bone": bone.name, "curves": curves, "rest": rest, "sign": sign,
                "quaternion": quaternion, "note": "jaw bone '%s'" % bone.name}
    return None


def _try_shape(rig):
    names = [n for n in face_sliders.names(rig) if _TEETH.search(n) and _LOWER.search(n) and not _UPPER.search(n)]
    if not names:
        return None
    return {"kind": "shape", "keys": names, "note": "teeth/tongue shape keys %s" % ", ".join(names)}


def _lower_teeth(scene, rig, open_key, mouth):
    """(how far the lower teeth/inside of the mouth go down with the open key, how far the lip does, whether
    any teeth were found), or None.
    Vertices of lower teeth/tongue bones when the model has them, else the small separate pieces of the face
    mesh behind the lips (WuWa: teeth and the inside of the mouth are part of the face mesh)."""
    to_rig = rig.matrix_world.inverted()
    inner_drop, lip_drop, found = 0.0, 0.0, False
    for obj in pm.character_meshes(scene, [rig]):
        keys = obj.data.shape_keys
        if not keys or open_key not in keys.key_blocks:
            continue
        mesh = obj.data
        count = len(mesh.vertices)
        basis, moved = np.empty(count * 3), np.empty(count * 3)
        keys.reference_key.data.foreach_get("co", basis)
        keys.key_blocks[open_key].data.foreach_get("co", moved)
        matrix = np.array(to_rig @ obj.matrix_world)
        basis = basis.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        down = basis[:, 2] - (moved.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])[:, 2]
        region = np.linalg.norm(basis - np.array(mouth), axis=1) < 0.03
        if not region.any():
            continue
        teeth = [g.index for g in obj.vertex_groups if _TEETH.search(g.name) and not _UPPER.search(g.name)]
        inner = np.zeros(count, dtype=bool)
        if teeth:
            weights = np.zeros(count)
            wanted = set(teeth)
            for vertex in mesh.vertices:
                for element in vertex.groups:
                    if element.group in wanted:
                        weights[vertex.index] = max(weights[vertex.index], element.weight)
            inner = (weights > 0.5) & region
        else:
            inner = _inner_pieces(mesh, basis, region, mouth)
        rest = region & ~inner
        if inner.any():
            found = True
            inner_drop = max(inner_drop, float(np.percentile(down[inner], 90)))
        if rest.any():
            lip_drop = max(lip_drop, float(np.percentile(down[rest], 98)))
    return (inner_drop, lip_drop, found) if lip_drop > 0.0 else None


def _inner_pieces(mesh, basis, region, mouth):
    """Vertices of the separate pieces of the mesh near the mouth that sit behind it (teeth, the inside of the
    mouth), apart from the biggest piece (the face skin)."""
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    edges = edges[region[edges[:, 0]] & region[edges[:, 1]]]
    label = np.arange(len(basis))
    for _ in range(500):   # connected pieces by label propagation (with pointer jumping)
        smallest = np.minimum(label[edges[:, 0]], label[edges[:, 1]])
        old = label.copy()
        np.minimum.at(label, edges[:, 0], smallest)
        np.minimum.at(label, edges[:, 1], smallest)
        label = label[label]
        if (label == old).all():
            break
    pieces, sizes = np.unique(label[region], return_counts=True)
    if len(pieces) < 2:
        return np.zeros(len(basis), dtype=bool)
    skin = pieces[sizes.argmax()]
    # the face looks along -Y in the rig's space; the skin's front sits in front of the inside of the mouth
    front = np.percentile(basis[region & (label == skin), 1], 5)
    inner = np.zeros(len(basis), dtype=bool)
    for piece, size in zip(pieces, sizes):
        chosen = region & (label == piece)
        if piece != skin and size >= 3 and basis[chosen, 1].mean() > front + 0.001 and \
                abs(basis[chosen, 2].mean() - mouth[2]) < 0.012:
            inner |= chosen
    return inner


def plan(context, rig, open_key):
    """What makes the lower jaw/teeth follow the mouth on this character (see the module notes): a dict with
    "kind" and "note" (said in the lipsync report), plus what to key."""
    scene = context.scene
    mouth = _mouth_centre(scene, rig, open_key)
    if mouth is None:
        return {"kind": "none", "note": "no mouth key to measure"}
    near = _near_bones(rig, mouth)
    weighted = {g.name for obj in pm.character_meshes(scene, [rig]) for g in obj.vertex_groups}
    keyed = {c.data_path for c in anim_utils.action_fcurves(rig) if len(c.keyframe_points)}
    with _ActionOff(rig):
        found = _try_control(context, rig, near, weighted, keyed) or _try_jaw(context, rig, near, weighted)
    context.view_layer.update()
    found = found or _try_shape(rig)
    if found is not None:
        return found
    measured = _lower_teeth(scene, rig, open_key, mouth)
    if measured and measured[2]:
        share = 100.0 * max(measured[0], 0.0) / measured[1]
        if measured[0] >= FOLLOWS * measured[1]:
            return {"kind": "keys", "note": "the mouth shape keys already move the lower teeth (%.0f%% of the lip)"
                    % share}
        return {"kind": "none", "note": "the teeth move only %.0f%% of the lip with the mouth keys and no jaw bone "
                                        "or face rig control was found; only the lips move" % share}
    return {"kind": "none", "note": "no jaw or teeth found; only the lips move"}


def amounts(opening, vowels, strength=1.0, follow=1.0):
    """Per frame: how far the jaw opens, 0 (closed) .. about 1 (a full A)."""
    shares = np.array([[w[v] for v in JAW] for w in vowels]) if vowels else np.zeros((len(opening), len(JAW)))
    jaw = shares @ np.array(list(JAW.values()))
    return np.clip(np.asarray(opening) * jaw * strength * follow, 0.0, 1.5)


def channel_values(found, amount):
    """{(data path, index): per-frame values} for "control" and "jaw" plans; `amount` from amounts()."""
    amount = np.asarray(amount, dtype=float)
    if found["kind"] == "control":
        return {found["curves"][0]: found["rest"][0] + amount * found["full"][0]}
    if found["kind"] == "jaw":
        half = amount * found["sign"] * JAW_ANGLE / 2.0
        if found["quaternion"]:   # about local X: (cos, sin, 0, 0)
            return {found["curves"][0]: np.cos(half), found["curves"][1]: np.sin(half)}
        return {found["curves"][0]: half * 2.0}
    return {}


def set_channel(rig, path, index, value):
    owner, _dot, prop = path.rpartition(".")
    getattr(rig.path_resolve(owner), prop)[index] = value


def set_pose(rig, found, amount):
    """Pose the jaw at one `amount` (no keys), for previews and tests."""
    for (path, index), values in channel_values(found, [amount]).items():
        set_channel(rig, path, index, float(values[0]))
    rig.update_tag()


def rest_values(found):
    """{(data path, index): value} with the jaw closed."""
    return dict(zip(found.get("curves", []), found.get("rest", [])))
