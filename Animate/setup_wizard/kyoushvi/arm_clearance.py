# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Walk arms that keep the hands off the hips (Kyoushvi, 2 Dec 2026: "swing tangan default masih menabrak pinggang").

A walk holds the upper arm at a body's angle from vertical (Female 8 degrees, Male 13). That angle ignores the
character: Kay's wide sleeves and belt meet at it. Before the walk is written, the hand and forearm points of the
character's meshes (vertices weighted most to DEF-forearm / DEF-hand / the fingers) are turned about the shoulder the
way the walk will turn them, at the swing's extremes and middle, and pushed outward one degree at a time until none
of them comes closer than a margin to the hip and thigh points (DEF-spine, DEF-spine.001, DEF-pelvis, DEF-thigh).
The bind pose is used: the hips there stand as in the walk; the walk's own hip sway is inside the margin.

Spec: docs/kyoushvi/specs/W-01.md. Test: tests/kyoushvi/w_01_arm_clearance_blender.py.
"""
import math

import bpy
from mathutils import Quaternion, Vector
from mathutils.kdtree import KDTree

SIDE_AXIS = Vector((1.0, 0.0, 0.0))
FRONT_AXIS = Vector((0.0, 1.0, 0.0))
UP_AXIS = Vector((0.0, 0.0, 1.0))
MAX_EXTRA = 35            # degrees: never push an arm further out than this (covers wide cuffs & hip badges)
MARGIN_SHARE = 0.015      # of the character's height (about 2.4 cm on a 1.6 m character)
_STOP = ("DEF-upper_arm", "DEF-shoulder", "DEF-spine.002", "DEF-shin", "DEF-foot", "DEF-toe")
_HIPS = ("DEF-spine", "DEF-spine.001")
_HIPS_PREFIX = ("DEF-pelvis", "DEF-thigh")
_ARM = ("DEF-forearm", "DEF-hand", "DEF-f_", "DEF-thumb", "DEF-palm")
_MAX_HIP_POINTS, _MAX_ARM_POINTS = 6000, 700
_CACHE = {}               # (rig, meshes and their vertex counts) -> (hip tree, {side: arm points}, height)


def _side(name):
    for side in ("L", "R"):
        if name.endswith("." + side) or ("." + side + ".") in name:
            return side
    return None


def _bone_kind(bones, name):
    """'hips', 'L', 'R' or None for a deforming bone (walks up parents so sleeve/twist/belt bones follow their limb)."""
    bone = bones.get(name)
    if bone is None or not bone.use_deform:
        return None
    cur = bone
    while cur is not None:
        cur_name = cur.name
        if cur_name.startswith(_ARM):
            return _side(cur_name)
        if cur_name.startswith(_STOP):
            return None
        if cur_name in _HIPS or cur_name.startswith(_HIPS_PREFIX):
            return "hips"
        cur = cur.parent
    return None


def _meshes(rig):
    return [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.visible_get()
            and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)]


def _thin(points, limit):
    if len(points) <= limit:
        return points
    step = len(points) / float(limit)
    return [points[int(i * step)] for i in range(limit)]


def _tree(points):
    if not points:
        return None
    tree = KDTree(len(points))
    for index, point in enumerate(points):
        tree.insert(point, index)
    tree.balance()
    return tree


def body_points(rig):
    """(hip KDTree or None, {"L": hand/forearm points, "R": ...}, character height), in the rig's space."""
    meshes = _meshes(rig)
    key = (rig.name, tuple(sorted((obj.name, len(obj.data.vertices)) for obj in meshes)))
    if key in _CACHE:
        return _CACHE[key]
    to_rig = rig.matrix_world.inverted()
    bones = rig.data.bones
    hips, arms, low, high = [], {"L": [], "R": []}, None, None
    for obj in meshes:
        # Only deforming bones of `rig` compete for a vertex's dominant group (ignores non-bone groups such as
        # PMX's `mmd_edge_scale`, which carries weight 1.0 on every vertex).
        deform = {group.index: _bone_kind(bones, group.name) for group in obj.vertex_groups
                  if group.name in bones and bones[group.name].use_deform}
        if not any(deform.values()):
            continue
        matrix = to_rig @ obj.matrix_world
        for vertex in obj.data.vertices:
            best, weight = None, 0.0
            for element in vertex.groups:
                if element.weight > weight and element.group in deform:
                    best, weight = element.group, element.weight
            kind = deform.get(best)
            if kind is None:
                continue
            point = matrix @ vertex.co
            (hips if kind == "hips" else arms[kind]).append(point)
    for obj in meshes:
        for corner in obj.bound_box:
            z = (to_rig @ obj.matrix_world @ Vector(corner)).z
            low, high = (z if low is None else min(low, z)), (z if high is None else max(high, z))
    result = (_tree(_thin(hips, _MAX_HIP_POINTS)),
              {side: _thin(points, _MAX_ARM_POINTS) for side, points in arms.items()},
              (high - low) if low is not None else 1.6)
    if len(_CACHE) > 8:
        _CACHE.clear()
    _CACHE[key] = result
    return result


def nearest(arm_points, tree):
    return min((tree.find(point)[2] for point in arm_points), default=float("inf"))


def extra_out(rig, arm, sign, rest_out, out, swing, arm_in, forearm=None, elbow_base=0.0, elbow_swing=0.0, sway=0.0):
    """Degrees to add to the arm's angle from vertical (`out`, radians) so the hand stays a margin off the hips over
    the swing (`swing` radians each way, `arm_in` radians inward when in front). Optional `forearm`, `elbow_base`
    and `elbow_swing` (radians) bend the forearm the way the walk does so sleeves clear front-hip accessories; `sway`
    (metres) widens the margin when the walk's hip sway is large. Returns 0 when nothing to measure."""
    tree, arms, height = body_points(rig)
    side = "L" if sign > 0 else "R"
    points = arms[side]
    if tree is None or not points or arm is None:
        return 0
    margin = max(MARGIN_SHARE * height, float(sway) + 0.012)
    pivot = arm.bone.head_local.copy()
    elbow_pivot, elbow_axis = None, None
    if forearm is not None:
        elbow_pivot = forearm.bone.head_local.copy()
        axis = (forearm.bone.tail_local - forearm.bone.head_local).cross(-FRONT_AXIS)
        if axis.length > 1e-6:
            elbow_axis = axis.normalized()
    # Pre-bend forearm/hand points about the forearm's own forward-bend axis (matches walk_generator._Rest.bend).
    # The arm passes the hips twice per cycle: straighter on the backswing, bent forward on the foreswing.
    bent_by_back = []
    for back, bend in (
        (0.0, 0.0),
        (0.0, elbow_base + 0.5 * elbow_swing),
        (-0.5, elbow_base + 0.75 * elbow_swing),
        (-1.0, elbow_base + elbow_swing),
        (0.5, elbow_base * 0.5),
        (1.0, 0.0),
    ):
        if elbow_axis is not None and bend > 1e-4:
            ebend = Quaternion(elbow_axis, bend)
            bent = [elbow_pivot + ebend @ (p - elbow_pivot) for p in points]
        else:
            bent = points
        bent_by_back.append((back, bent))
    for extra in range(0, MAX_EXTRA + 1):
        drop = rest_out - (out + math.radians(extra))
        clear = True
        for back, bent in bent_by_back:
            turn = (Quaternion(UP_AXIS, -sign * arm_in * max(-back, 0.0))
                    @ Quaternion(SIDE_AXIS, swing * back)
                    @ Quaternion(FRONT_AXIS, sign * drop))
            if any(tree.find(pivot + turn @ (point - pivot))[2] < margin for point in bent):
                clear = False
                break
        if clear:
            return extra
    return MAX_EXTRA
