# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-17 outcome measures for the hands: how a fist, a relaxed hand and a spread hand look on the character's mesh.

Spec: docs/kyoushvi/specs/Q-17.md. Finding SECONDARY-15 (AUDIT-10.json), row Q-17 (ROADMAP-10.md).

What is measured, on the skinned mesh of each hand (never the evaluated mesh: WuWa meshes evaluate empty in a
background run, CLAUDE.md), read by manual skinning (rest co x pose_bone.matrix x bone.matrix_local^-1, weighted):
    tip distance per finger: the distance (m) from the finger's pad (the distal half of the tip segment's
                 vertices) to the palm surface (BVH of the palm's and the thumb metacarpal's triangles: a fist's
                 fingertips land on both). Unsigned: the palm is an open surface.
    into palm    per finger: triangle pairs where its tip segment crosses the palm surface (BVH overlap), minus
                 those crossing on the modelled hand.
                 ROADMAP Q-17: at Fist 1 every fingertip 1 cm or less from the palm.
    thumb        the distance from the thumb's pad to the closed index and middle fingers (it rests on them).
    crossings    finger-finger mesh intersections (BVHTree.overlap between different fingers' triangles), minus
                 the pairs that already touch on the modelled hand (webbing, shared vertices).
                 ROADMAP Q-17: 0 at Fist 1.
    thumb facing the angle (degrees) between the thumb pad's direction (the way Rigify's own thumb curl moves the
                 tip, read on the rig) and the way to the nearest point of the index finger.
    curl         per finger: how far (degrees) the tip segment turned from the modelled hand, in the hand's frame.
    span         index tip to pinky tip (m).
A part of the hand is found by vertex group: a group whose bone is, or sits under, a Rigify finger segment or
hand bone ("DEF-"/"ORG-" + f_index.01.L, ..., hand.L, palm.0N.L): WuWa skins ORG-, Endfield/NTE/PMX DEF-.
Each vertex goes to its strongest group.

Blender scenario (run as a script; nothing is saved, the harness results are opened read-only):

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_17_hands.py -- \
        [--root <checkout>] [--only Changli,Yvonne] [--out result.json]

prints METRIC lines per character and hand, on the add-on in <checkout> (default: this one), so the same script
measures an older checkout (the BEFORE numbers): Make Hand Sliders (timed), the modelled hand, Fist 1, Relax Hands,
Spread 1 and Fist 1 with Spread 0. Nothing here imports the add-on's measuring code; only its slider API is driven
(set_up, home_of, prop_name, relax, all_props).
"""
import json
import math
import os
import re
import sys
import time
from pathlib import Path

HARNESS = Path(os.environ.get("ANIMATE_HARNESS", "E:/Keshii/Dev/test-runs"))
FILES = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Jinhsi": "runs2/WUWA_JINHSI/Jinhsi_result.blend",
         "Carlotta": "runs2/WUWA_CARLOTTA/Carlotta_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
         "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend", "Mint": "runs2/NTE_MINT_SWIMSUIT/Mint_result.blend",
         "Elyms": "runs2/NTE_ELYMS/Elyms_result.blend", "Laevatain": "runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend"}
SIDES = ("L", "R")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
CLOSING = ("index", "middle", "ring", "pinky")           # the fingers whose tips reach the palm
_BONE = {"thumb": "thumb", "index": "f_index", "middle": "f_middle", "ring": "f_ring", "pinky": "f_pinky"}
_FINGER_OF = {v: k for k, v in _BONE.items()}
_PART = re.compile(r"^(?:DEF-|ORG-)?(thumb|f_index|f_middle|f_ring|f_pinky)\.0([123])\.(L|R)$")
_PALM = re.compile(r"^(?:DEF-|ORG-)?(?:hand|palm\.0[1-4])\.(L|R)$")
PAD_FROM = 0.5      # the pad: tip-segment vertices from this share of the segment's length on (rest pose)
# The surface a fist's fingertips land on: the palm and the ball of the thumb (its metacarpal, Rigify thumb.01)
CONTACT = (("palm", 0), ("thumb", 1))
# ROADMAP-10 Q-17 (verify): "All 8 characters at Fist 1: tips 1 cm or less from the palm, 0 finger intersections"
ROADMAP_TIP_GAP = 0.010
ROADMAP_CROSSINGS = 0
# docs/kyoushvi/specs/Q-17.md criterion 3 (spec, assumption; question 3): the thumb is not one of "every fingertip",
# its pad rests on the closed index and middle fingers, 1 cm or less from them (not in them: crossings count it)
SPEC_THUMB_GAP = 0.010


# ---------------------------------------------------------------- the hand's mesh
def part_of(bones, name):
    """("index", 3, "L") / ("palm", 0, "L") for a bone that is, or sits under, a finger segment or the hand; or
    None."""
    bone = bones.get(name)
    while bone is not None:
        match = _PART.match(bone.name)
        if match:
            return _FINGER_OF[match.group(1)], int(match.group(2)), match.group(3)
        match = _PALM.match(bone.name)
        if match:
            return "palm", 0, match.group(1)
        bone = bone.parent
    return None


def _segment_bone(rig, finger, segment, side):
    """The rest bone along which a finger segment lies (DEF, else ORG)."""
    bones = rig.data.bones
    for prefix in ("DEF-", "ORG-"):
        bone = bones.get("%s%s.%02d.%s" % (prefix, _BONE[finger], segment, side))
        if bone is not None:
            return bone
    return None


class HandMesh:
    """The vertices and triangles of one hand on a character's meshes, ready to be skinned in armature space."""

    def __init__(self, rig, side, meshes):
        from mathutils import Vector
        self.rig, self.side = rig, side
        bones = rig.data.bones
        to_rig = rig.matrix_world.inverted()
        self.rest, self.part, self.weights = [], [], []    # per hand vertex
        self.tris = {}                                     # finger / "palm" -> [(i, j, k)]
        self.pad = {f: [] for f in FINGERS}                # finger -> hand vertex indices of its pad
        for obj in meshes:
            groups = {g.index: g.name for g in obj.vertex_groups}
            deform = {i: n for i, n in groups.items() if n in bones and bones[n].use_deform}
            parts = {i: part_of(bones, n) for i, n in deform.items()}
            local = {}
            matrix = to_rig @ obj.matrix_world
            for vertex in obj.data.vertices:
                strongest = max(((g.weight, g.group) for g in vertex.groups if g.group in deform), default=None)
                if strongest is None or strongest[0] <= 0.0:
                    continue
                part = parts[strongest[1]]
                if part is None or part[2] != side:
                    continue
                total = sum(g.weight for g in vertex.groups if g.group in deform and g.weight > 0.0)
                weights = [(deform[g.group], g.weight / total) for g in vertex.groups
                           if g.group in deform and g.weight > 0.0]
                local[vertex.index] = len(self.rest)
                self.rest.append(matrix @ Vector(vertex.co))
                self.part.append(part)
                self.weights.append(weights)
            mesh = obj.data
            mesh.calc_loop_triangles()
            for tri in mesh.loop_triangles:
                ids = [local.get(v) for v in tri.vertices]
                if None in ids:
                    continue
                kinds = {self.part[i][0] for i in ids}
                if len(kinds) == 1:
                    self.tris.setdefault(kinds.pop(), []).append(tuple(ids))
                if all(self.part[i][:2] in CONTACT for i in ids):
                    self.tris.setdefault("contact", []).append(tuple(ids))
                parts = {self.part[i][:2] for i in ids}
                if len(parts) == 1 and next(iter(parts))[1] == 3:
                    self.tris.setdefault(next(iter(parts))[0] + "_tip", []).append(tuple(ids))
        for finger in FINGERS:
            bone = _segment_bone(rig, finger, 3, side)
            if bone is None:
                continue
            head, tail = bone.head_local, bone.tail_local
            axis = tail - head
            length2 = axis.length_squared or 1.0
            for i, part in enumerate(self.part):
                if part[0] == finger and part[1] == 3 and (self.rest[i] - head).dot(axis) / length2 >= PAD_FROM:
                    self.pad[finger].append(i)

    def usable(self):
        """True when this hand has a palm and a pad on every finger that closes onto it."""
        return bool(self.tris.get("palm")) and all(self.pad[f] and self.tris.get(f) for f in CLOSING)

    def skinned(self):
        """Every hand vertex where the pose puts it now (armature space). Call after view_layer.update()."""
        pose = self.rig.pose.bones
        bones = self.rig.data.bones
        cache = {}

        def deform(name):
            if name not in cache:
                cache[name] = pose[name].matrix @ bones[name].matrix_local.inverted()
            return cache[name]

        out = []
        for co, weights in zip(self.rest, self.weights):
            point = co * 0.0
            for name, weight in weights:
                point += (deform(name) @ co) * weight
            out.append(point)
        return out

    def tree(self, points, kinds):
        from mathutils.bvhtree import BVHTree
        tris = [t for kind in kinds for t in self.tris.get(kind, [])]
        if not tris:
            return None
        return BVHTree.FromPolygons(points, tris, all_triangles=True, epsilon=0.0)


def dimensions(rig, hand):
    """{"palm_thickness_cm", "finger_radius_cm"} of the modelled hand: the palm's smallest extent (its vertices
    along their least-spread principal axis), and the median distance of the middle segments' vertices to their
    bone's line. These size the synthetic test hand (docs/kyoushvi/specs/Q-17.md)."""
    from mathutils import Matrix
    palm = [co for co, part in zip(hand.rest, hand.part) if part[0] == "palm"]
    out = {"palm_thickness_cm": None, "finger_radius_cm": None}
    if len(palm) >= 4:
        centre = sum(palm[1:], palm[0].copy()) / len(palm)
        cov = Matrix(((0.0,) * 3,) * 3)
        for co in palm:
            d = co - centre
            for r in range(3):
                for c in range(3):
                    cov[r][c] += d[r] * d[c]
        axis = _least_axis(cov)
        values = [(co - centre).dot(axis) for co in palm]
        out["palm_thickness_cm"] = _cm(max(values) - min(values))
    radii = []
    for finger in CLOSING:
        bone = _segment_bone(rig, finger, 2, hand.side)
        if bone is None:
            continue
        head, direction = bone.head_local, (bone.tail_local - bone.head_local).normalized()
        for co, part in zip(hand.rest, hand.part):
            if part[0] == finger and part[1] == 2:
                d = co - head
                radii.append((d - direction * d.dot(direction)).length)
    if radii:
        radii.sort()
        out["finger_radius_cm"] = _cm(radii[len(radii) // 2])
    return out


def _least_axis(cov):
    """The unit eigenvector of a symmetric 3x3 matrix with the smallest eigenvalue (power iteration on the
    shifted matrix)."""
    from mathutils import Matrix, Vector
    shift = sum(cov[i][i] for i in range(3))
    inverse = Matrix.Identity(3) * shift - cov      # largest eigenvalue of this = smallest of cov
    vector = Vector((0.577, 0.577, 0.577))
    for _step in range(200):
        nxt = inverse @ vector
        if nxt.length < 1e-12:
            break
        vector = nxt.normalized()
    return vector


def nearest(tree, points, ids):
    """The smallest distance (m) from the points `ids` to the surface in `tree`, or None. Unsigned: the palm is an
    open surface, and a signed distance flips where a point passes its edge (Changli's index: +0.83 -> -1.02 cm
    between two steps)."""
    best = None
    for i in ids:
        distance = tree.find_nearest(points[i])[3]
        if distance is not None and (best is None or distance < best):
            best = distance
    return best


def into_palm(hand, points, rest_points):
    """{finger: triangle pairs where its tip segment crosses the palm surface}, minus the pairs crossing on the
    modelled hand."""
    out = {}
    for finger in CLOSING:
        tip, palm = hand.tree(points, [finger + "_tip"]), hand.tree(points, ["contact"])
        rest_tip, rest_palm = hand.tree(rest_points, [finger + "_tip"]), hand.tree(rest_points, ["contact"])
        if tip is None or palm is None:
            continue
        out[finger] = len(set(tip.overlap(palm)) - set(rest_tip.overlap(rest_palm)))
    return out


def crossing_pairs(hand, points):
    """{(finger a, finger b): set of triangle index pairs that intersect}."""
    trees = {f: hand.tree(points, [f]) for f in FINGERS}
    out = {}
    for n, a in enumerate(FINGERS):
        for b in FINGERS[n + 1:]:
            if trees[a] is not None and trees[b] is not None:
                out[(a, b)] = set(trees[a].overlap(trees[b]))
    return out


# ---------------------------------------------------------------- the hand on the rig
def _seg(rig, finger, segment, side):
    for prefix in ("DEF-", "ORG-"):
        bone = rig.pose.bones.get("%s%s.%02d.%s" % (prefix, _BONE[finger], segment, side))
        if bone is not None:
            return bone
    return None


def _hand_bone(rig, side):
    return rig.pose.bones.get("DEF-hand.%s" % side) or rig.pose.bones.get("ORG-hand.%s" % side)


def tip_directions(rig, side):
    """{finger: the tip segment's direction in the hand bone's frame} (unit vectors)."""
    hand = _hand_bone(rig, side)
    frame = hand.matrix.to_3x3().inverted() if hand is not None else None
    out = {}
    for finger in FINGERS:
        bone = _seg(rig, finger, 3, side)
        if bone is None or frame is None:
            continue
        out[finger] = (frame @ (bone.tail - bone.head)).normalized()
    return out


def curls(rest, now):
    """{finger: degrees the tip segment turned from `rest` to `now`} (tip_directions results)."""
    return {f: math.degrees(rest[f].angle(now[f], 0.0)) for f in rest if f in now}


def thumb_pad_local(rig, side, layer):
    """The thumb pad's direction in the tip segment's own frame: where Rigify's own thumb curl (its master scaled
    down a moment) moves the tip. None without a thumb master. The master is put back."""
    master = rig.pose.bones.get("thumb.01_master.%s" % side)
    bone = _seg(rig, "thumb", 3, side)
    if master is None or bone is None:
        return None
    saved = master.scale.copy()
    layer.update()
    frame = bone.matrix.to_3x3().inverted()
    before = bone.tail.copy()
    try:
        master.scale = (saved.x, saved.y * 0.8, saved.z)
        layer.update()
        moved = bone.tail - before
    finally:
        master.scale = saved
        layer.update()
    return (frame @ moved).normalized() if moved.length > 1e-7 else None


def tip_frame(rig, side):
    """The thumb's tip segment's rotation (3x3, armature space) where the pose puts it now, or None."""
    bone = _seg(rig, "thumb", 3, side)
    return None if bone is None else bone.matrix.to_3x3()


def thumb_facing(rig, side, hand, points, pad_local, frame=None):
    """Degrees between the thumb pad's direction and the way to the nearest point of the index finger. `frame` is
    the thumb tip's tip_frame() in the same pose as `points` (default: the pose now). Before 27 Nov 2026 the frame
    was read after the measures had put the hand back open, so the reported angle mixed an open thumb's pad with
    the fist's mesh."""
    if pad_local is None or not hand.pad["thumb"]:
        return None
    tree = hand.tree(points, ["index"])
    frame = tip_frame(rig, side) if frame is None else frame
    if tree is None or frame is None:
        return None
    pad = frame @ pad_local
    tip = sum((points[i] for i in hand.pad["thumb"]), points[0] * 0.0) / len(hand.pad["thumb"])
    location = tree.find_nearest(tip)[0]
    if location is None or (location - tip).length < 1e-7:
        return 0.0
    return math.degrees(pad.angle(location - tip, 0.0))


# ---------------------------------------------------------------- a synthetic hand for the tests
# Sized from the eight harness characters (before, 26 Nov 2026, docs/kyoushvi/specs/Q-17.md): finger radius median
# 0.51 cm (0.46-0.71), palm smallest extent 2.7-3.6 cm on the WuWa/NTE hands whose palm group holds the palm only.
TEST_PALM_THICKNESS = 0.030
TEST_FINGER_RADIUS = 0.005


def palmar(rig, side, layer):
    """The unit direction the palm faces (rig space): where Rigify's own middle-finger curl moves its tip, with the
    part along the hand bone taken out. The master is put back."""
    master = rig.pose.bones["f_middle.01_master.%s" % side]
    tip = _seg(rig, "middle", 3, side)
    hand = _hand_bone(rig, side)
    saved = master.scale.copy()
    layer.update()
    before = tip.tail.copy()
    try:
        master.scale = (saved.x, saved.y * 0.5, saved.z)
        layer.update()
        moved = tip.tail - before
    finally:
        master.scale = saved
        layer.update()
    along = (hand.tail - hand.head).normalized()
    return (moved - along * moved.dot(along)).normalized()


def _box(centre, axes, half):
    """8 corners and 6 outward quads of a box."""
    from itertools import product
    corners = [centre + axes[0] * (sx * half[0]) + axes[1] * (sy * half[1]) + axes[2] * (sz * half[2])
               for sx, sy, sz in product((-1, 1), repeat=3)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return corners, [_outward(corners, f, centre) for f in faces]


def _outward(points, face, centre):
    a, b, c = (points[i] for i in face[:3])
    normal = (b - a).cross(c - a)
    middle = sum((points[i] for i in face), points[0] * 0.0) / len(face)
    return tuple(face) if normal.dot(middle - centre) >= 0.0 else tuple(reversed(face))


def _tube(head, tail, radius, sides=8):
    """A closed prism around head->tail: (points, faces)."""
    from mathutils import Vector
    axis = (tail - head).normalized()
    other = Vector((1.0, 0.0, 0.0)) if abs(axis.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    u = axis.cross(other).normalized()
    v = axis.cross(u)
    ring = [u * math.cos(2 * math.pi * k / sides) + v * math.sin(2 * math.pi * k / sides) for k in range(sides)]
    points = [head + r * radius for r in ring] + [tail + r * radius for r in ring] + [head.copy(), tail.copy()]
    centre = (head + tail) / 2.0
    faces = [_outward(points, (k, (k + 1) % sides, sides + (k + 1) % sides, sides + k), centre) for k in range(sides)]
    faces += [_outward(points, (2 * sides, (k + 1) % sides, k), centre) for k in range(sides)]
    faces += [_outward(points, (2 * sides + 1, sides + k, sides + (k + 1) % sides), centre) for k in range(sides)]
    return points, faces


def build_test_hand(bpy, rig, thickness=TEST_PALM_THICKNESS, radius=TEST_FINGER_RADIUS):
    """A skinned mesh of both hands on a generated Rigify rig (which has no mesh): a palm slab weighted to
    DEF-hand, and a closed tube per finger segment weighted rigidly to its DEF bone. Returns the object."""
    from mathutils import Vector
    layer = bpy.context.view_layer
    layer.update()
    bones = rig.data.bones
    points, faces, groups = [], [], []
    for side in SIDES:
        hand = bones["DEF-hand.%s" % side]
        knuckles = [bones["DEF-%s.01.%s" % (_BONE[f], side)].head_local for f in CLOSING]
        wrist = hand.head_local
        along = (sum(knuckles, Vector()) / len(knuckles) - wrist)
        length = along.length
        along.normalize()
        normal = palmar(rig, side, layer)
        across = normal.cross(along).normalized()
        spread = [(k - wrist).dot(across) for k in knuckles]
        centre = wrist + along * (length / 2.0) + across * ((max(spread) + min(spread)) / 2.0)
        half = (length / 2.0, (max(spread) - min(spread)) / 2.0 + radius, thickness / 2.0)
        corners, quads = _box(centre, (along, across, normal), half)
        base = len(points)
        points += corners
        faces += [tuple(base + i for i in q) for q in quads]
        groups += ["DEF-hand.%s" % side] * len(corners)
        for finger in FINGERS:
            for segment in (1, 2, 3):
                bone = bones["DEF-%s.%02d.%s" % (_BONE[finger], segment, side)]
                tube, tube_faces = _tube(bone.head_local, bone.tail_local, radius)
                base = len(points)
                points += tube
                faces += [tuple(base + i for i in f) for f in tube_faces]
                groups += [bone.name] * len(tube)
    mesh = bpy.data.meshes.new("Q17 Hands")
    world = rig.matrix_world
    mesh.from_pydata([world @ p for p in points], [], faces)
    mesh.update()
    obj = bpy.data.objects.new("Q17 Hands", mesh)
    bpy.context.scene.collection.objects.link(obj)
    for name in sorted(set(groups)):
        obj.vertex_groups.new(name=name)
    for index, name in enumerate(groups):
        obj.vertex_groups[name].add([index], 1.0, "REPLACE")
    modifier = obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = rig
    layer.update()
    return obj


# ---------------------------------------------------------------- one character
def _meshes(rig, scene):
    return [o for o in scene.objects if o.type == "MESH"
            and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]


def _find_rig(bpy):
    return next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.pose is not None
                 and "f_index.01_master.L" in o.pose.bones), None)


def measure_rig(bpy, hs, rig, label):
    """Every Q-17 measure on one rig with hand meshes; drives the add-on's hand sliders. Returns a dict."""
    scene, layer = bpy.context.scene, bpy.context.view_layer
    scene.ky_character = rig
    layer.objects.active = rig
    meshes = _meshes(rig, scene)
    hands = {s: HandMesh(rig, s, meshes) for s in SIDES}
    result = {"character": label, "sides": {}}
    pads = {s: thumb_pad_local(rig, s, layer) for s in SIDES}
    started = time.perf_counter()
    if hasattr(hs, "make_steps"):   # a job since Q-17: count its steps and the longest one
        steps, count, longest, last = hs.make_steps(rig), 0, 0.0, started
        try:
            while True:
                next(steps)
                now = time.perf_counter()
                count, longest, last = count + 1, max(longest, now - last), now
        except StopIteration:
            longest = max(longest, time.perf_counter() - last)
        result["make_steps"], result["make_longest_step_seconds"] = count, round(longest, 3)
    else:
        hs.set_up(rig)
    result["make_seconds"] = round(time.perf_counter() - started, 2)
    result["fit"] = hs.fit_of(rig) if hasattr(hs, "fit_of") else None   # what Make recorded (Q-17 and later)

    def put(**values):
        for prop in hs.all_props():
            home = hs.home_of(rig, prop)
            if prop in home:
                home[prop] = 0.0
        for name, value in values.items():
            hs.home_of(rig, name)[name] = value
        rig.update_tag()
        layer.update()

    def state(side):
        points = hands[side].skinned()
        return points, tip_directions(rig, side), tip_frame(rig, side)

    put()
    rest = {s: state(s) for s in SIDES}
    rest_pairs = {s: crossing_pairs(hands[s], rest[s][0]) for s in SIDES}
    put(**{hs.prop_name("fist", s): 1.0 for s in SIDES})
    fist = {s: state(s) for s in SIDES}
    put(**{hs.prop_name("spread", s): 1.0 for s in SIDES})
    spread = {s: state(s) for s in SIDES}
    put()
    hs.relax(rig)
    layer.update()
    relaxed_values = {p: round(float(hs.home_of(rig, p)[p]), 3) for p in hs.all_props() if p in hs.home_of(rig, p)}
    relaxed = {s: state(s) for s in SIDES}
    put()
    for side in SIDES:
        hand = hands[side]
        out = {"usable": hand.usable(), "vertices": len(hand.rest),
               "triangles": {k: len(v) for k, v in hand.tris.items()}}
        out.update(dimensions(rig, hand))
        if hand.usable():
            points = fist[side][0]
            palm = hand.tree(points, ["contact"])
            out["fist_tip_distance_cm"] = {f: _cm(nearest(palm, points, hand.pad[f])) for f in CLOSING}
            out["fist_tip_into_palm"] = into_palm(hand, points, rest[side][0])
            rest_palm = hand.tree(rest[side][0], ["contact"])
            out["rest_tip_distance_cm"] = {f: _cm(nearest(rest_palm, rest[side][0], hand.pad[f])) for f in CLOSING}
            on = hand.tree(points, ["index", "middle"])
            out["fist_thumb_distance_cm"] = _cm(nearest(on, points, hand.pad["thumb"])) if on else None
            pairs = crossing_pairs(hand, points)
            out["fist_crossings"] = {"%s-%s" % k: len(v - rest_pairs[side].get(k, set()))
                                     for k, v in pairs.items() if v - rest_pairs[side].get(k, set())}
            out["rest_touching_pairs"] = sum(len(v) for v in rest_pairs[side].values())
            relaxed_pairs = crossing_pairs(hand, relaxed[side][0])
            out["relaxed_crossings"] = {"%s-%s" % k: len(v - rest_pairs[side].get(k, set()))
                                        for k, v in relaxed_pairs.items() if v - rest_pairs[side].get(k, set())}
            out["fist_thumb_facing_deg"] = _round(thumb_facing(rig, side, hand, points, pads[side], fist[side][2]))
        out["fist_curl_deg"] = {f: round(v, 1) for f, v in curls(rest[side][1], fist[side][1]).items()}
        out["relaxed_curl_deg"] = {f: round(v, 1) for f, v in curls(rest[side][1], relaxed[side][1]).items()}
        result["sides"][side] = out
    result["relaxed_values"] = relaxed_values
    result["span_cm"] = {}
    for name, poses in (("rest", rest), ("fist", fist), ("spread", spread)):
        result["span_cm"][name] = {s: _cm(_tip_span(hands[s], poses[s][0])) for s in SIDES}
    return result


def _tip_span(hand, points):
    """Index pad to pinky pad, centre to centre (m)."""
    if not hand.pad["index"] or not hand.pad["pinky"]:
        return None
    centre = [sum((points[i] for i in hand.pad[f]), points[0] * 0.0) / len(hand.pad[f]) for f in ("index", "pinky")]
    return (centre[0] - centre[1]).length


def _cm(value):
    return None if value is None else round(value * 100.0, 2)


def _round(value):
    return None if value is None else round(value, 1)


def verdict(result):
    """The ROADMAP Q-17 checks of one measured character: {name: (ok, detail)}."""
    out = {}
    for side, data in result["sides"].items():
        if not data.get("usable"):
            out["%s: the %s hand has a palm and finger pads on the mesh" % (result["character"], side)] = (False, data)
            continue
        gaps = data["fist_tip_distance_cm"]
        out["%s %s: Fist 1, every fingertip 1 cm or less from the palm" % (result["character"], side)] = (
            all(g is not None and g <= ROADMAP_TIP_GAP * 100.0 for g in gaps.values()), gaps)
        out["%s %s: Fist 1, no fingertip goes into the palm" % (result["character"], side)] = (
            not any(data["fist_tip_into_palm"].values()), data["fist_tip_into_palm"])
        out["%s %s: Fist 1, 0 finger-finger intersections" % (result["character"], side)] = (
            sum(data["fist_crossings"].values()) == ROADMAP_CROSSINGS, data["fist_crossings"])
        thumb = data.get("fist_thumb_distance_cm")
        out["%s %s: Fist 1, the thumb's pad 1 cm or less from the closed index and middle (its own target)" % (
            result["character"], side)] = (thumb is not None and thumb <= SPEC_THUMB_GAP * 100.0, thumb)
    return out


# ---------------------------------------------------------------- script
def _raise(error):
    raise error


def main(argv):
    import addon_utils
    root = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv else Path(__file__).resolve().parents[3]
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else list(FILES)
    sys.path.insert(0, str(root))
    import bpy
    results = {"root": str(root), "characters": {}}
    failed = 0
    for name in only:
        bpy.ops.wm.open_mainfile(filepath=str(HARNESS / FILES[name]), load_ui=False)
        addon_utils.enable("rigify", default_set=True, handle_error=_raise)
        addon_utils.enable("setup_wizard", default_set=True, handle_error=_raise)
        from setup_wizard.kyoushvi import hand_sliders as hs
        rig = _find_rig(bpy)
        if rig is None:
            print("METRIC %s no Rigify hand rig" % name, flush=True)
            failed += 1
            continue
        if hs.is_set_up(rig):
            hs.remove(rig)
        data = measure_rig(bpy, hs, rig, name)
        results["characters"][name] = data
        print("METRIC %s make_seconds %s relaxed %s span %s" % (
            name, data["make_seconds"], {k: v for k, v in data["relaxed_values"].items() if v}, data["span_cm"]),
            flush=True)
        for side, sd in data["sides"].items():
            print("METRIC %s %s %s" % (name, side, json.dumps(sd, sort_keys=True)), flush=True)
        for check_name, (ok, detail) in verdict(data).items():
            print("%s %s - %s" % ("PASS" if ok else "RED", check_name, detail), flush=True)
    if out is not None:
        out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return failed


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) else 0)
