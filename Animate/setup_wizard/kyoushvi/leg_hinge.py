# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-28: a metarig leg gets a forward knee hinge before Rigify generates the rig.

Rigify's 'automatic' leg turns the thigh and shin around the normal of the plane the rest leg lies in
(rigify.utils.bones.compute_chain_x_axis). A leg straighter than about thigh length / 100 falls back to the thigh's
own X axis. Expykit leaves NTE's Bip001 roll on the metarig, with the thigh's X along the front-back axis, so a
straight NTE leg (Elyms: knee 0.3 mm off the hip-ankle line) got a sideways hinge. Blender's IK cannot bend a
straight chain either, so the leg also stretched (thigh 0.42 -> 0.34 m). A knee bent toward the other leg gives a
sideways hinge too, whatever the roll.

ensure_forward_knees() changes only a leg whose knee bends forward less than MIN_BEND of its hip-ankle length, or
bends more than SIDE_LIMIT to the side of straight ahead: it moves the knee (thigh tail and shin head) to the front of
the hip-ankle line at the same height, and turns the thigh and shin X axis to the forward hinge. Hips, ankles and all
other bones keep their place; a leg that already bends forward (Nanally 10.8 mm, Mint 7.9 mm) is not touched, so its
generated rig stays the same. Pure mathutils on the metarig's Edit Mode bones.
"""
import math

from mathutils import Vector

MIN_BEND = 0.005                        # forward knee offset, ratio of the hip-ankle length (Elyms: 4.4 mm)
SIDE_LIMIT = math.tan(math.radians(10))  # sideways / forward knee offset a leg may keep
FRONT = Vector((0.0, -1.0, 0.0))        # Blender's front, for a foot with no direction on the floor
SIDES = ("L", "R")


def forward_of(foot):
    """Unit direction the foot points on the floor, in rig space."""
    flat = Vector((foot.vector.x, foot.vector.y, 0.0)) if foot is not None else Vector()
    return flat.normalized() if flat.length > 1e-6 else FRONT.copy()


def leg_frame(thigh, shin, foot):
    """(down, front, hinge) unit axes of a leg: down = hip to ankle, front = the foot's way square to down,
    hinge = the axis a forward-bending knee turns around (Rigify's X, +X for a character facing -Y)."""
    down = (shin.tail - thigh.head).normalized()
    forward = forward_of(foot)
    front = forward - down * down.dot(forward)
    front = front.normalized() if front.length > 1e-6 else FRONT.copy()
    return down, front, front.cross(down)


def knee_offset(thigh, shin, foot):
    """(forward, sideways) offset of the knee from the hip-ankle line, in metres along the leg's front and hinge."""
    down, front, hinge = leg_frame(thigh, shin, foot)
    knee = thigh.tail - thigh.head
    off = knee - down * down.dot(knee)
    return off.dot(front), off.dot(hinge)


def _align_x(bone, axis):
    """Roll `bone` so its X axis is `axis` made square to the bone."""
    y = bone.y_axis
    x = axis - y * y.dot(axis)
    if x.length > 1e-6:
        bone.align_roll(x.normalized().cross(y))   # align_roll aims Z; Z = X x Y


def ensure_forward_knees(edit_bones, sides=SIDES):
    """Give each metarig leg a forward knee bend and hinge where it lacks one.
    Returns {side: (forward_mm_before, sideways_mm_before, knee_moved_mm)} for the legs it changed."""
    changed = {}
    for side in sides:
        thigh = edit_bones.get("thigh." + side)
        shin = edit_bones.get("shin." + side)
        if thigh is None or shin is None:
            continue
        foot = edit_bones.get("foot." + side)
        length = (shin.tail - thigh.head).length
        if length < 1e-6:
            continue
        forward, sideways = knee_offset(thigh, shin, foot)
        if forward >= MIN_BEND * length and abs(sideways) <= SIDE_LIMIT * forward:
            continue
        down, front, hinge = leg_frame(thigh, shin, foot)
        along = down.dot(thigh.tail - thigh.head)
        move = thigh.head + down * along + front * max(forward, MIN_BEND * length) - thigh.tail
        thigh_tail, shin_head = thigh.tail + move, shin.head + move
        thigh.tail = thigh_tail
        shin.head = shin_head
        for bone in (thigh, shin):
            _align_x(bone, hinge)
        changed[side] = (forward * 1000.0, sideways * 1000.0, move.length * 1000.0)
    return changed
