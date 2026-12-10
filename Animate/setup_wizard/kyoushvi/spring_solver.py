# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Spring solver v2: hair and cloth chains as damped springs that live in seconds (ROADMAP-10 Q-10 and Q-11).

Audit SECONDARY-01, -03, -06, -12, -V3 (Q-10) and SECONDARY-02, -07, -13, PERF-V2 (Q-11). The solver before Q-10
(sway_spring.Spring until Q-10) counted in frames: the same Feel rang at 3.0, 3.75 and 7.5 Hz at 24, 30 and 60 fps;
its drag acted on the armature-space velocity, so hair streamed whenever the body travelled; it ignored the rig
object's own motion; every bake started with the hair dropping. This module is numpy only (no bpy at import):
sway_spring reads the pose and writes the keys, this module does the physics.

Model, per strand bone (a chain is a list of bones, root first; a bone's parent may be a bone of another chain)
    - the bone's tip is a particle on a sphere of the bone's length around its head (its parent's simulated tip);
    - it is pulled toward its animated direction (its rest relative to its parent as animated, so the user's own
      hair keys are the target) hung from that head, with natural frequency f (Hz) and damping ratio zeta. Aiming
      at the swinging parent instead drives every bone at its own frequency and the swing grows down the chain;
    - inertia is relative to the point the chain hangs from (the head's pivot, the hips), its turning left out:
      the damping acts on the speed relative to that point, so a body travelling or swaying at a steady speed drags
      nothing (SECONDARY-01) while a head turn is resisted by the hair's inertia (it lags, overshoots once, settles);
      `follow` (per chain class) blends in the bone's own animated speed for parts that move with the head (bangs).
      The same reference speed comes off the end-of-step target, so steady travel leads nothing either (L-spring2);
    - gravity acts only as the change from the rest orientation: a still rest pose has no sag to add (SECONDARY-12);
    - world space, rig.matrix_world included: a jump keyed on the object moves the hair the same as one keyed on the
      torso (SECONDARY-06);
    - fixed STEP_RATE (120 Hz) steps on a clock counted from the first frame (the sum timebase.fixed_steps gives;
      fractional frames allowed), the body pose interpolated between the samples it is given: 24, 30 and 60 fps give
      the same motion in seconds (SECONDARY-03). sway_spring samples sub-frames where the body jumps within a frame;
    - a body part moving faster than CARRY_SPEED (a cut, a CONSTANT key) carries the hair for the part above it;
    - a soft limit (past SOFT_LIMIT of the angle limit the spring stiffens) and a hard one (MAX_SPRING_ANGLE in
      sway_spring, smaller where the strand's mesh reaches behind the pivot), both around the animated direction. A
      bone coming back out of the soft limit is damped by SOFT_RETURN_ZETA of its stiffening: the limit takes up a
      swing instead of flinging it back (W-10);
    - PREROLL_SECONDS of pre-roll holding the first frame's pose, then the tips start with the body's velocity (no
      drop at the first frame, SECONDARY-12); where the animation moves before the bake's first frame (a bake of the
      preview range, a re-bake from the middle of a walk), sway_spring simulates the second before it instead, so the
      hair goes on with the motion it had there (L-spring2).
    One step: the dynamics of every bone in one vectorized pass, then the bones put back on their chains depth by
    depth (a bone's head is its parent's new tip), then the colliders, all bones at once.

Feel and chain classes (SECONDARY-V3)
    Feel(frequency_hz, damping_ratio, gravity_ms2): what a preset means. A chain's class (BANGS, SIDE, BACK, AHOGE,
    STRAND for hair, CLOTH, ACCESSORY for clothes; classify()) scales it, the chain's length scales the frequency by
    sqrt(L_REF / length) (a longer strand swings slower, like a pendulum), and the frequency is graded from the root
    (stiffer) to the tip (GRADE). bone_feels() gives each bone its numbers; a chain's first bone may carry its own
    Feel (sway_spring.FEEL_PROP).

Collisions (Q-11), every bone at once in each step
    - capsules around the body's deform bones (the largest push wins, not their sum: SECONDARY-02);
    - shells (the face, the chest and back) as spherical depth maps (DepthMap, built once per bake from the
      outermost surface by ray casts, PERF-V2), looked up for the tip, the middle and mesh points of each bone; at
      the edge of the map's surface a nearest-surface query decides (the BVH find_nearest fallback);
    - spheres (breasts, SECONDARY-13) that follow their bone;
    - colliders are iterated together COLLIDE_ROUNDS times; a bone in contact keeps its contact for a HYSTERESIS
      band and its speed along the contact normal is dropped (no bounce, no pressing in: no jitter, so the 1-2-1
      filter of B-24 is gone);
    - R8: other objects of the scene (Colliders.obstacles, sway_spring.SceneObstacles: a car, a seat, the floor), after
      the body, chain by chain from the root down (a bone's head is where its parent ends up), each pushed all the
      way out: a hard surface. A bone resting on one may bend up to OBSTACLE_LIMIT from where it hangs (a skirt
      lying on the seat behind the hips), and its soft limit does not press it back in.

Use
    layout = Layout(parents, roots, lengths, feels, limits, rest_gravity, windows)
    solver = Solver(layout, fps, Colliders(...))
    out = solver.start(pose, frame)          # pose: Pose(roots, rigid, capsules, spheres, holders), all world space
    #                                          (or start(pose, frame - n, until=frame): a pre-roll to advance through)
    out = solver.advance(pose, frame)        # a later frame (or sub-frame); Output(rotations, heads, tips, deltas, ...)
    solver.frame_done()                      # clear the per-frame clamp / contact flags
    state = solver.state(); solver.restore(state)   # continue a bake from an earlier state (partial re-bake, D-11)
"""
import copy
import math
import re
from collections import namedtuple

import numpy as np

from setup_wizard.kyoushvi import timebase

STEP_RATE = 120.0          # solver steps per second (fixed, whatever the scene's fps)
PREROLL_SECONDS = 1.0      # the first frame's pose held this long before the first frame
PREROLL_HZ = 3.0           # during the pre-roll every bone rings at least this fast, critically damped (it settles)
L_REF = 0.25               # metres: a chain of this length swings at the Feel's frequency
LENGTH_SCALE = (0.6, 2.2)  # the sqrt(L_REF / length) factor stays within these
GRADE = (1.3, 0.7)         # frequency factor at the root and at the tip of a chain
SOFT_LIMIT = 0.4           # past this share of its angle limit a bone stiffens (a lock of hair resists bending more
SOFT_GAIN = 30.0           # the further it bends): at the limit its spring is 1 + SOFT_GAIN times as stiff
SOFT_RETURN_ZETA = 0.4     # W-10: damping ratio of that stiffening while a bone comes back out (_soft_return)
MAX_HZ = 14.0              # no bone rings faster than this (keeps 120 Hz steps stable)
BETWEEN_ROUNDS = 1         # collider rounds on the steps between two samples (they are not keyed)
COLLIDE_ROUNDS = 3         # capsules and shells pushed together this many times on the step that ends a sample
#                            (pushing all the way out at once made a lock resting on a two-curve bust shake: b24)
HYSTERESIS = 0.0015        # metres: a bone in contact stays in contact until it is this far out again
RELAX = 0.25                # share of a collider's push applied per round
_PUSH_MIN = 1e-5           # metres: a smaller push is no push (no endless rounds over rounding)
RING_SLACK = 0.15          # a skirt's neighbouring joints stay within 15 % of their rest distance (Q-11)
RING_ROUNDS = 2
CULL_REACH = 0.05          # metres: colliders further than this from a strand bone at a sample are not tested
#                            until the next sample (a strand moves a few cm relative to the body in a frame)
CARRY_SPEED = 5.0          # m/s: a body part moving faster than this (a cut, a CONSTANT key) carries the hair along
#                            for the part above it, instead of whipping the chain (a head moves 2-3 m/s at most)
_DOWN = np.array((0.0, 0.0, -1.0))
# W-04: the bones are put back on their chains root first (follow the leader): each tip is moved onto its head's new
# place, which puts the head's motion into the tip's speed and none back into the head. A long chain then gained energy
# at every step (a 1 degree hip yaw sent a 25-bone chain to its limit). The dynamic follow-the-leader correction (Muller
# et al. 2012, "Fast Simulation of Inextensible Hair and Fur") takes this share of each child's correction off its
# parent's tip speed.
FTL_DAMPING = 0.9
OBSTACLE_LIMIT = math.radians(110.0)   # R8: the angle limit of a bone resting on another object (at least its own)
RESTING_SECONDS = 0.1   # R8: a bone counts as resting this long after it last touched another object (else its limit
#                         flipped wide/narrow every step and the skirt on a seat shimmered like rippling water)
RING_RELEASE_SECONDS = 0.5   # R8: a skirt ring pair waits this long after one of its tips last rested on an object
OBSTACLE_FRICTION = 0.8   # R8: share of a touching bone's sliding speed (relative to the body) lost per step

Feel = namedtuple("Feel", "frequency damping gravity")   # Hz, damping ratio, m/s²

# class -> (frequency factor, damping factor, gravity factor, follow). follow: how much the damping follows the bone's
# own animated motion (1: it moves with the head like a rigid part, turning included) rather than only the point its
# chain hangs from (0: a head turn is resisted by the hair's inertia, so it lags and then catches up)
CLASSES = {
    # STRAND (L-spring2): damping 0.85 and follow 0.25. Once a travelling body no longer pulled every tip ahead
    # (SECONDARY-01), a 20 cm lock lagged 1.4 cm at a landing instead of 2.1 (q_10 J2): less damping gives the follow-
    # through back, and a quarter of follow keeps a 25 cm lock off its clamp in a fast dance all the same (q_10 C2)
    "STRAND": (1.0, 0.85, 1.0, 0.25),     # hair that is none of the below
    "BANGS": (3.0, 2.0, 0.5, 1.0),        # in front of the face: follow the head closely
    "SIDE": (1.1, 1.0, 1.0, 0.5),         # side locks beside the face
    "BACK": (0.95, 0.9, 1.0, 0.0),        # long hair down the back: slower, one clear overshoot
    "AHOGE": (1.5, 1.2, 0.2, 1.0),        # a lock standing up from the crown: springy, gravity barely bends it
    "CLOTH": (1.0, 1.0, 1.0, 0.0),        # skirts, coats, capes
    "ACCESSORY": (1.15, 0.9, 1.0, 0.5),   # short clothes chains: ribbons, tassels, earrings
    # W-04: a tail modelled sticking out (Kay: 25 bones straight back from the spine). Gravity is a change from rest
    # for every other class, so it stayed a rod; a tail hangs (HANG) and swings slowly with the hips
    "TAIL": (0.8, 0.9, 1.6, 0.0),
}
# W-04: share of the modelled sag a class gives up, so gravity bends it from its rest shape (1: the whole of gravity)
HANG = {"TAIL": 1.0}
TAIL_NAMES = re.compile(r"(?<!pony)tail|shippo|尻尾|しっぽ", re.IGNORECASE)   # not a ponytail (hair, hangs already)


def classify(part, points, head=None, name=""):
    """The class of a chain from its rest joints (armature space, root first) and the head it hangs near.

    part: "HAIR" or "CLOTHES". points: [(x, y, z)] heads of the bones and the last tail. head: (centre, radius) of
    the head in armature space, or None. name: the chain's first bone. Rigify faces -Y."""
    points = np.asarray(points, dtype=float)
    length = float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())
    if is_tail(points, length, head, name):
        return "TAIL"
    if part == "CLOTHES":
        return "ACCESSORY" if length < 0.12 else "CLOTH"
    span = points[-1] - points[0]
    if span[2] > 0.5 * (np.linalg.norm(span) + 1e-12):
        return "AHOGE"
    if head is None:
        return "BACK" if length >= 0.3 else "STRAND"
    centre, radius = np.asarray(head[0], dtype=float), float(head[1])
    root, tip = points[0] - centre, points[-1] - centre
    if tip[1] < -0.35 * radius and length < 0.25:
        return "BANGS"
    if abs(root[0]) > 0.45 * radius and tip[1] < 0.3 * radius and length < 0.35:
        return "SIDE"
    if length >= 0.3:
        return "BACK"
    return "STRAND"


def is_tail(points, length, head=None, name=""):
    """W-04: a tail: named so, or a long chain from below the head that sticks out sideways or backwards at rest."""
    if length < 0.2:
        return False
    if TAIL_NAMES.search(name or ""):
        return True
    if head is None:
        return False
    centre, radius = np.asarray(head[0], dtype=float), float(head[1])
    span = points[-1] - points[0]
    low = points[0][2] < centre[2] - 3.0 * radius
    level = math.hypot(span[0], span[1]) > 0.7 * (np.linalg.norm(span) + 1e-12)
    return bool(low and level)


def bone_feels(feel, chain_class, lengths):
    """[(frequency Hz, damping ratio, gravity m/s², follow)] for the bones of one chain (root first)."""
    f_mul, z_mul, g_mul, follow = CLASSES[chain_class]
    total = max(float(sum(lengths)), 1e-6)
    scale = min(max(math.sqrt(L_REF / total), LENGTH_SCALE[0]), LENGTH_SCALE[1])
    count = len(lengths)
    out = []
    for index in range(count):
        share = index / (count - 1) if count > 1 else 0.0
        grade = GRADE[0] + (GRADE[1] - GRADE[0]) * share
        frequency = min(float(feel.frequency) * f_mul * scale * grade, MAX_HZ)
        out.append((max(frequency, 0.05), min(max(float(feel.damping) * z_mul, 0.02), 2.0),
                    float(feel.gravity) * g_mul, follow))
    return out


# ---------------------------------------------------------------- small vector math on arrays
def rotations(matrices):
    """(N,4,4) -> rotation (N,3,3) with unit columns, translation (N,3), uniform scale (N,)."""
    m = np.asarray(matrices, dtype=float)
    basis = m[:, :3, :3]
    scale = np.linalg.norm(basis, axis=1)            # column lengths (N,3)
    rotation = basis / np.maximum(scale[:, None, :], 1e-12)
    return rotation, m[:, :3, 3].copy(), scale.mean(axis=1)


def quat_from_matrix(r):
    """(N,3,3) rotations -> (N,4) unit quaternions (w, x, y, z) with w >= 0 (vectorized Shepperd's method)."""
    r = np.asarray(r, dtype=float)
    m00, m11, m22 = r[:, 0, 0], r[:, 1, 1], r[:, 2, 2]
    candidates = np.stack((
        np.stack((1.0 + m00 + m11 + m22, r[:, 2, 1] - r[:, 1, 2], r[:, 0, 2] - r[:, 2, 0], r[:, 1, 0] - r[:, 0, 1]), 1),
        np.stack((r[:, 2, 1] - r[:, 1, 2], 1.0 + m00 - m11 - m22, r[:, 0, 1] + r[:, 1, 0], r[:, 0, 2] + r[:, 2, 0]), 1),
        np.stack((r[:, 0, 2] - r[:, 2, 0], r[:, 0, 1] + r[:, 1, 0], 1.0 - m00 + m11 - m22, r[:, 1, 2] + r[:, 2, 1]), 1),
        np.stack((r[:, 1, 0] - r[:, 0, 1], r[:, 0, 2] + r[:, 2, 0], r[:, 1, 2] + r[:, 2, 1], 1.0 - m00 - m11 + m22), 1),
    ), axis=1)                                   # (N, 4 cases, 4): each is 4 q_k q (k = w, x, y, z)
    pick = np.argmax(np.stack((m00 + m11 + m22, m00, m11, m22), axis=1), axis=1)
    q = candidates[np.arange(len(r)), pick]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q[q[:, 0] < 0.0] *= -1.0
    return q


def matrix_from_quat(q):
    """(N,4) (w, x, y, z) -> (N,3,3). (A faster product form was tried in L-spring2: its last-bit rounding grows
    through the skirt's contacts on Changli into a 29 cm different panel by frame 257; the bakes stay as they were.)"""
    q = np.asarray(q, dtype=float)
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    out = np.empty((len(q), 3, 3))
    out[:, 0, 0] = 1 - 2 * (y * y + z * z)
    out[:, 0, 1] = 2 * (x * y - w * z)
    out[:, 0, 2] = 2 * (x * z + w * y)
    out[:, 1, 0] = 2 * (x * y + w * z)
    out[:, 1, 1] = 1 - 2 * (x * x + z * z)
    out[:, 1, 2] = 2 * (y * z - w * x)
    out[:, 2, 0] = 2 * (x * z - w * y)
    out[:, 2, 1] = 2 * (y * z + w * x)
    out[:, 2, 2] = 1 - 2 * (x * x + y * y)
    return out


def q_multiply(a, b):
    """(N,4) Hamilton products a ⊗ b of (w, x, y, z) quaternions (b applied first, in a's frame)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    aw, ax, ay, az = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    bw, bx, by, bz = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    return np.stack((aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw), axis=1)


def quat_from_euler(angles, order):
    """(N,3) Euler angles (x, y, z, radians) in a Blender rotation order ("XYZ": X first, then Y, then Z) ->
    (N,4) quaternions (w, x, y, z)."""
    angles = np.asarray(angles, dtype=float).reshape(-1, 3)
    out = np.tile((1.0, 0.0, 0.0, 0.0), (len(angles), 1))
    for axis in order:   # the first axis is applied first: q = q_last ⊗ ... ⊗ q_first
        index = "XYZ".index(axis)
        half = angles[:, index] / 2.0
        q = np.zeros((len(angles), 4))
        q[:, 0] = np.cos(half)
        q[:, 1 + index] = np.sin(half)
        out = q_multiply(q, out)
    return out


def quat_from_axis_angle(values):
    """(N,4) Blender axis-angle values (angle, x, y, z) -> (N,4) quaternions."""
    values = np.asarray(values, dtype=float).reshape(-1, 4)
    axis = values[:, 1:]
    norm = np.linalg.norm(axis, axis=1, keepdims=True)
    axis = np.where(norm > 1e-12, axis / np.maximum(norm, 1e-12), (0.0, 1.0, 0.0))
    half = values[:, 0] / 2.0
    return np.concatenate((np.cos(half)[:, None], axis * np.sin(half)[:, None]), axis=1)


def q_inverse(q):
    """(N,4) inverses of (w, x, y, z) quaternions (any length)."""
    q = np.asarray(q, dtype=float)
    return q * np.array((1.0, -1.0, -1.0, -1.0)) / np.sum(q * q, axis=1, keepdims=True)


def q_continuous(q):
    """(N,4) the same rotations, each on the near side of the one before (smooth interpolation between keys)."""
    q = np.array(q, dtype=float).reshape(-1, 4)
    if len(q) < 2:
        return q
    dots = np.einsum("ni,ni->n", q[1:], q[:-1])
    # a quaternion is negated when it points away from the one before as that one ended up: the negations compound
    # down the row (a running count), and a dot of exactly 0 keeps the quaternion as it is, which starts the count again
    count = np.cumsum(np.concatenate(([0], (dots < 0.0).astype(np.int64))))
    restart = np.concatenate(([True], dots == 0.0))
    since = np.maximum.accumulate(np.where(restart, np.arange(len(q)), 0))
    return q * np.where((count - count[since]) % 2 == 1, -1.0, 1.0)[:, None]


def nlerp(q0, q1, share):
    """Normalized linear interpolation of quaternion arrays (the short way round)."""
    q1 = np.where((np.sum(q0 * q1, axis=1) < 0.0)[:, None], -q1, q1)
    q = q0 * (1.0 - share) + q1 * share
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def swing(a, b):
    """(N,3,3) rotations taking unit vectors a to unit vectors b the shortest way (no twist):
    R = c I + [v]x + v v^T / (1 + c), with v = a x b and c = a . b (Rodrigues)."""
    ax, ay, az = a[:, 0], a[:, 1], a[:, 2]
    bx, by, bz = b[:, 0], b[:, 1], b[:, 2]
    vx, vy, vz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    c = ax * bx + ay * by + az * bz
    k = 1.0 / np.maximum(1.0 + c, 1e-9)
    v = np.stack((vx, vy, vz), axis=1)
    # v v^T k, then c I + [v]x added in one go (the same sums as entry by entry: L-spring2, half the calls)
    out = v[:, :, None] * v[:, None, :] * k[:, None, None]
    out.reshape(-1, 9)[:] += np.stack((c, -vz, vy, vz, c, -vx, -vy, vx, c), axis=1)
    return out


def delta_quaternions(local):
    """(N,3) unit directions in the target bone's frame -> (N,4) rotations from its Y axis to them (no twist)."""
    q = np.stack((1.0 + local[:, 1], local[:, 2], np.zeros(len(local)), -local[:, 0]), axis=1)
    norm = np.linalg.norm(q, axis=1, keepdims=True)
    flat = norm[:, 0] < 1e-9   # pointing straight back: half a turn about X
    q[flat] = (0.0, 1.0, 0.0, 0.0)
    norm[flat] = 1.0
    return q / norm


def _unit(v):
    length = np.sqrt(np.einsum("ni,ni->n", v, v))   # np.linalg.norm costs several times more on small arrays
    return v / np.maximum(length, 1e-12)[:, None], length


def _soft_return(v_new, soft, w2, dirs, rigid_axis, cosine, body_speed, dt):
    """W-10: damp the bones coming back out of the soft limit (in place). soft: (rows, extra), the bones past the soft
    limit and how many times as stiff their spring is (w2 already holds that). The stiffening stored what a swing put
    into it and gave it all back on the way out: a lock the head flung into its limit was flung back as hard and
    whipped from limit to limit (Kay's long locks turned 16 degrees per 1/60 s at p99 on a walk, p90 under 6).
    Only the speed back towards the animated direction, relative to where the body carries the tip, is damped, at
    SOFT_RETURN_ZETA of the stiffening's own spring (w2 * (extra - 1) / extra); the bone's own spring and damping and
    any motion further out are left as they are, so a head turn still lags and overshoots once (q_10 H). Implicit
    (1 / (1 + k dt)): stable at any stiffness."""
    rows, extra = soft
    side = _unit(dirs[rows] - rigid_axis[rows] * cosine[rows][:, None])[0]   # away from the animated direction
    out = _dot(v_new[rows] - body_speed[rows], side)
    back = out < 0.0
    if not back.any():
        return
    rows, side, out, extra = rows[back], side[back], out[back], extra[back]
    k = 2.0 * SOFT_RETURN_ZETA * np.sqrt(w2[rows, 0] * (extra - 1.0) / extra)
    v_new[rows] -= side * (out * (k * dt / (1.0 + k * dt)))[:, None]


# ---------------------------------------------------------------- shells: the face, the chest and back
class DepthMap:
    """The outermost surface of a shell as a radius per direction from its centre (holder bone space).

    rows cover the polar angle from +Z (0..pi), cols the azimuth (-pi..pi). radius[row, col] is NaN where no surface
    lies that way. Built once per bake by ray casts (from_rays); lookups are vectorized and bilinear.

    Where the map cannot be trusted, nearest() decides (the BVH find_nearest fallback): at the edge of its surface (a
    cell with no surface next to one with) and where the outermost surface jumps between neighbouring cells by more
    than JUMP (the gap between two breasts, a chin over the neck: seen from the centre, the surface there is two
    surfaces, and a point next to the jump would be pushed back and forth between them). nearest: callable(points
    (M,3) holder space) -> (closest (M,3), outward normals (M,3), found (M,) bool); None: no fallback."""

    JUMP = 0.01   # holder units (metres on a rig of scale 1)
    NEAR_BAND = 0.01   # holder units: an unsure point this far outside the outermost surface of its cell is not asked

    def __init__(self, centre, reach, radius, nearest=None):
        self.centre = np.asarray(centre, dtype=float)
        self.reach = float(reach)
        self.radius = np.asarray(radius, dtype=float)
        self.rows, self.cols = self.radius.shape
        self.nearest = nearest
        r = self.radius
        unknown = np.isnan(r)
        filled = np.where(unknown, 0.0, r)
        jump = np.zeros_like(unknown)
        for neighbour, known in ((np.roll(filled, 1, axis=1), ~np.roll(unknown, 1, axis=1)),
                                 (np.roll(filled, -1, axis=1), ~np.roll(unknown, -1, axis=1)),
                                 (np.vstack((filled[:1], filled[:-1])), ~np.vstack((unknown[:1], unknown[:-1]))),
                                 (np.vstack((filled[1:], filled[-1:])), ~np.vstack((unknown[1:], unknown[-1:])))):
            jump |= ~unknown & known & (np.abs(filled - neighbour) > self.JUMP)
        self.unsure = jump   # cells where the map is not the surface to trust
        # per cell as _lookup floors a point into it: the four corners it blends, whether the map is unsure there and
        # the outermost surface a corner knows, gathered once (L-spring2: a lookup was eight gathers and a stack)
        below = np.minimum(np.arange(self.rows) + 1, self.rows - 1)
        right = (np.arange(self.cols) + 1) % self.cols
        corners = np.stack((r, r[:, right], r[below], r[below][:, right]), axis=-1).reshape(-1, 4)
        nan = np.isnan(corners)
        self._corners = corners
        self._cell_unsure = (jump | jump[:, right] | jump[below] | jump[below][:, right]).reshape(-1) | (
            nan.any(axis=1) & ~nan.all(axis=1))
        known = ~nan
        self._cell_outer = np.where(known.any(axis=1), np.where(known, corners, -np.inf).max(axis=1), np.nan)

    @classmethod
    def directions(cls, rows, cols):
        theta = (np.arange(rows) + 0.5) * math.pi / rows
        phi = -math.pi + (np.arange(cols) + 0.5) * 2.0 * math.pi / cols
        t, p = np.meshgrid(theta, phi, indexing="ij")
        return np.stack((np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)), axis=-1)

    @classmethod
    def from_rays(cls, centre, reach, outermost, rows=96, cols=192, nearest=None):
        """outermost: callable(direction (3,)) -> distance to the outermost surface that way, or None."""
        dirs = cls.directions(rows, cols)
        radius = np.full((rows, cols), np.nan)
        for row in range(rows):
            for col in range(cols):
                found = outermost(dirs[row, col])
                if found is not None:
                    radius[row, col] = found
        return cls(centre, reach, radius, nearest)

    def _lookup(self, points):
        offset = np.asarray(points, dtype=float) - self.centre
        dirs, distance = _unit(offset)
        theta = np.arccos(np.clip(dirs[:, 2], -1.0, 1.0))
        phi = np.arctan2(dirs[:, 1], dirs[:, 0])
        r = theta / math.pi * self.rows - 0.5
        c = (phi + math.pi) / (2.0 * math.pi) * self.cols - 0.5
        r0 = np.clip(np.floor(r).astype(int), 0, self.rows - 1)
        fr = np.clip(r - r0, 0.0, 1.0)
        c0 = np.floor(c).astype(int)
        fc = c - c0
        c0 %= self.cols
        cell = r0 * self.cols + c0
        corners = self._corners[cell]
        value = (corners[:, 0] * (1 - fr) * (1 - fc) + corners[:, 1] * (1 - fr) * fc
                 + corners[:, 2] * fr * (1 - fc) + corners[:, 3] * fr * fc)
        # unsure: next to a jump or at the edge of the surface (a corner without one). outer: the outermost surface any
        # corner of the cell knows; a point further out than that (plus NEAR_BAND) is outside whatever the surface
        # does inside the cell, so it needs no nearest-surface query (PERF-V2)
        return dirs, distance, value, self._cell_unsure[cell], self._cell_outer[cell]

    def near(self, points, keep, margin):
        """(M,) bool: the points within `margin` of keeping `keep` from the surface, or where the map is unsure."""
        _dirs, distance, value, unsure, _outer = self._lookup(points)
        return ((distance - value) < keep + margin) | (unsure & (distance < self.reach))

    def radius_at(self, points):
        """(M,3) holder-space points -> (unit directions (M,3), distance from the centre (M,), surface radius (M,):
        NaN where the map has no surface in that direction)."""
        dirs, distance, value, _unsure, _outer = self._lookup(points)
        return dirs, distance, value

    def clearance(self, points):
        """How far each point is outside the surface (negative: inside), NaN with no surface that way."""
        _dirs, distance, value = self.radius_at(points)
        return distance - value

    def push(self, points, keep, clearance=False):
        """(M,3) points and the gap (M,) each keeps -> (M,3) moves that put them `keep` outside (zero if already);
        with clearance=True also each point's clearance (NaN where nothing says)."""
        points = np.asarray(points, dtype=float)
        dirs, distance, value, unsure, outer = self._lookup(points)
        gap = distance - value
        move = np.zeros_like(points)
        if self.nearest is not None:
            ask = unsure & (distance < self.reach) & ~(distance > outer + keep + self.NEAR_BAND)
        else:
            ask = np.zeros(len(points), dtype=bool)
        trusted = ~np.isnan(value) & ~ask
        inside = trusted & (gap < keep)
        move[inside] = self.centre + dirs[inside] * (value[inside] + keep[inside])[:, None] - points[inside]
        if ask.any():
            where = np.flatnonzero(ask)
            closest, normals, found = self.nearest(points[where])
            signed = np.sum((points[where] - closest) * normals, axis=1)
            gap[where] = np.where(found, signed, np.nan)
            need = found & (signed < keep[where])
            pick = where[need]
            # out along the surface's normal until `keep` from its tangent plane (the point's own projection)
            move[pick] = normals[need] * (keep[pick] - signed[need])[:, None]
        if clearance:
            return move, gap
        return move


class NearestCache:
    """A nearest-surface query asked once per cell of a voxel grid and kept (PERF-V2).

    query: callable(points (M,3)) -> (closest (M,3), outward normals (M,3), found (M,) bool), one BVH find_nearest per
    point. A point is answered from its voxel's centre: the surface there as a plane (closest point and normal), so
    the signed distance (point - closest) . normal stays continuous to within the surface's curvature over SIZE.
    A strand resting on the chest asks the same few hundred voxels every step: after the first frames nearly no
    query reaches the BVH. Voxels are kept sparsely (sorted keys), so a large shell costs only the cells asked."""

    SIZE = 0.003   # metres on a rig of scale 1 (holder units)

    def __init__(self, query, size=SIZE):
        self.query = query
        self.size = float(size)
        self.keys = np.zeros(0, dtype=np.int64)
        self.closest = np.zeros((0, 3))
        self.normal = np.zeros((0, 3))
        self.found = np.zeros(0, dtype=bool)
        self.asked = 0   # voxels sent to the BVH (for the cost report)

    _SPAN = 1 << 20   # voxel coordinates are packed into one int64 key: +-2^19 voxels (+-1.5 km at 3 mm) per axis

    def _key(self, cells):
        c = cells + (self._SPAN >> 1)
        return (c[:, 0] * self._SPAN + c[:, 1]) * self._SPAN + c[:, 2]

    def __call__(self, points):
        points = np.asarray(points, dtype=float)
        cells = np.floor(points / self.size).astype(np.int64)
        keys = self._key(cells)
        at = np.searchsorted(self.keys, keys)
        known = (at < len(self.keys)) & (self.keys[np.minimum(at, len(self.keys) - 1)] == keys) \
            if len(self.keys) else np.zeros(len(keys), dtype=bool)
        if not known.all():
            fresh, first = np.unique(keys[~known], return_index=True)
            centres = (cells[~known][first] + 0.5) * self.size
            closest, normal, found = self.query(centres)
            self.asked += len(fresh)
            merged = np.concatenate((self.keys, fresh))
            order = np.argsort(merged, kind="stable")
            self.keys = merged[order]
            self.closest = np.concatenate((self.closest, np.asarray(closest, dtype=float).reshape(-1, 3)))[order]
            self.normal = np.concatenate((self.normal, np.asarray(normal, dtype=float).reshape(-1, 3)))[order]
            self.found = np.concatenate((self.found, np.asarray(found, dtype=bool)))[order]
            at = np.searchsorted(self.keys, keys)
        return self.closest[at], self.normal[at], self.found[at]


class Shell:
    """A depth map that follows a holder bone, and what each strand bone keeps from it.

    holder: index into Pose.holders. tip/mid: per strand bone (B,) gap kept (NaN: the bone ignores this shell).
    samples: (bone index, offset in the bone's rest frame (3,), gap kept) rows for mesh points of the strands."""

    def __init__(self, depth, holder, tip, mid, samples=()):
        self.depth, self.holder = depth, int(holder)
        self.tip = np.asarray(tip, dtype=float)
        self.mid = np.asarray(mid, dtype=float)
        rows = list(samples)
        self.sample_bone = np.array([r[0] for r in rows], dtype=np.int64)
        self.sample_offset = np.array([r[1] for r in rows], dtype=float).reshape(-1, 3)
        self.sample_keep = np.array([r[2] for r in rows], dtype=float)


class Colliders:
    """Everything a bake keeps the strands off. Units: armature space (sizes scale with the rig object's scale).

    capsules: [(bone index (B,), capsule index (into Pose.capsules), radius)] pairs; spheres: [(bone index, sphere index
    (into Pose.spheres), radius)]; shells: [Shell]. obstacles (R8): other objects, world space, anything with
    near(heads, tips, reach) -> rows and push(heads, tips) -> (hit, moves, normals) (sway_spring.SceneObstacles)."""

    def __init__(self, capsules=(), spheres=(), shells=(), obstacles=None):
        pairs = list(capsules)
        self.cap_bone = np.array([p[0] for p in pairs], dtype=np.int64)
        self.cap_index = np.array([p[1] for p in pairs], dtype=np.int64)
        self.cap_radius = np.array([p[2] for p in pairs], dtype=float)
        balls = list(spheres)
        self.ball_bone = np.array([p[0] for p in balls], dtype=np.int64)
        self.ball_index = np.array([p[1] for p in balls], dtype=np.int64)
        self.ball_radius = np.array([p[2] for p in balls], dtype=float)
        self.shells = list(shells)
        self.obstacles = obstacles

    def __bool__(self):
        return bool(len(self.cap_bone) or len(self.ball_bone) or self.shells or self.obstacles is not None)




# ---------------------------------------------------------------- the solver
class Layout:
    """The static description of the bones a solver moves, in an order where every parent comes first.

    parents: (B,) index of the parent strand bone, or -1 when the parent is not simulated (then roots[b] says which
    of Pose.roots is its parent). lengths: (B,) bone lengths (armature units). feels: (B,4) Hz, damping ratio, m/s²,
    follow.
    limits: (B,) the largest angle (radians) a bone swings from its target. rest_gravity: (B,3) armature-space down
    in each bone's rest frame (the sag its modelled shape already holds). windows: (B,2) first and last frame the
    bone is simulated (outside them it follows its target)."""

    def __init__(self, parents, roots, lengths, feels, limits, rest_gravity, windows, rings=()):
        self.parents = np.asarray(parents, dtype=np.int64).reshape(-1)
        self.roots = np.asarray(roots, dtype=np.int64).reshape(-1)
        self.lengths = np.asarray(lengths, dtype=float).reshape(-1)
        feels = np.asarray(feels, dtype=float)
        feels = feels.reshape(len(feels), -1) if feels.size else np.zeros((0, 4))
        self.omega = 2.0 * math.pi * feels[:, 0]
        self.zeta = feels[:, 1]
        self.gravity = feels[:, 2]
        self.follow = feels[:, 3] if feels.shape[1] > 3 else np.zeros(len(feels))
        self.limits = np.asarray(limits, dtype=float).reshape(-1)
        self.rest_gravity = np.asarray(rest_gravity, dtype=float).reshape(-1, 3)
        self.windows = np.asarray(windows, dtype=float).reshape(-1, 2)
        count = len(self.parents)
        depth = np.zeros(count, dtype=np.int64)
        for index, parent in enumerate(self.parents.tolist()):
            if parent >= index:
                raise ValueError("bone %d comes before its parent %d" % (index, parent))
            depth[index] = depth[parent] + 1 if parent >= 0 else 0
        self.levels = [np.flatnonzero(depth == d) for d in range(int(depth.max()) + 1)] if count else []
        self.anchors = np.zeros(count, dtype=np.int64)   # the Pose.roots row each bone's chain hangs from
        for index, parent in enumerate(self.parents.tolist()):
            self.anchors[index] = self.anchors[parent] if parent >= 0 else self.roots[index]
        self.count = count
        # skirts (Q-11, SECONDARY-07): (bone a, bone b, rest distance between their tips) for the joints at the same
        # depth of neighbouring chains around the hips; the solver keeps each within RING_SLACK of its rest distance
        ring = np.asarray(list(rings), dtype=float).reshape(-1, 3)
        self.ring_a, self.ring_b = ring[:, 0].astype(np.int64), ring[:, 1].astype(np.int64)
        self.ring_rest = ring[:, 2]


Pose = namedtuple("Pose", "roots rigid capsules spheres holders")
# roots (C,4,4): world matrices of the chains' unsimulated parents (their origins anchor the damping); rigid (B,4,4):
# every strand bone's world matrix as animated, with no spring (the spring's own curves muted); capsules (K,2,3): world
# head and tail of each capsule; spheres (S,3): world centres; holders (H,4,4): world matrices of the shells' holders.

Output = namedtuple("Output", "rotations heads tips deltas clamped contacts")
# rotations (B,3,3), heads and tips (B,3): the simulated bones in world space. deltas (B,4): each bone's rotation from
# its target (its animated pose on its simulated parent) to where it is, in the bone's own frame (w, x, y, z).
# clamped / contacts (B,) bool: bones that reached their angle limit / touched a collider since frame_done().

_Step = namedtuple("_Step", "anchors rigid_r rigid_h rigid_s capsules spheres holders")


def _decompose(matrices):
    m = np.asarray(matrices, dtype=float).reshape(-1, 4, 4)
    r, t, s = rotations(m)
    return quat_from_matrix(r) if len(m) else np.zeros((0, 4)), r, t, s


class _Frame:
    """One frame's pose decomposed once (quaternions, translations, scales): the steps in between interpolate."""
    __slots__ = ("anchors", "rigid", "capsules", "spheres", "holders")

    def __init__(self, pose, order=None):
        roots = np.asarray(pose.roots, dtype=float).reshape(-1, 4, 4)
        self.anchors = roots[:, :3, 3].copy()
        rigid = np.asarray(pose.rigid, dtype=float).reshape(-1, 4, 4)
        self.rigid = _decompose(rigid if order is None else rigid[order])   # order: the solver's bone order
        self.capsules = np.asarray(pose.capsules, dtype=float).reshape(-1, 2, 3)
        self.spheres = np.asarray(pose.spheres, dtype=float).reshape(-1, 3)
        self.holders = _decompose(pose.holders)


def _mix(a, b, share):
    """(rotations, translations, scales) a share of the way from decomposed a to decomposed b."""
    qa, _ra, ta, sa = a
    qb, rb, tb, sb = b
    if share >= 1.0 or not len(qa):
        return rb, tb, sb
    return matrix_from_quat(nlerp(qa, qb, share)), ta + (tb - ta) * share, sa + (sb - sa) * share


def _between(a, b, share):
    rigid_r, rigid_h, rigid_s = _mix(a.rigid, b.rigid, share)
    return _Step(a.anchors + (b.anchors - a.anchors) * share, rigid_r, rigid_h, rigid_s,
                 a.capsules + (b.capsules - a.capsules) * share, a.spheres + (b.spheres - a.spheres) * share,
                 _mix(a.holders, b.holders, share) if len(b.holders[0]) else None)


class _Lerp:
    """_mix between two decomposed sets with what every share needs worked out once (the quaternions on the same side,
    the differences): the steps between two samples all interpolate the same pair (L-spring2)."""
    __slots__ = ("q0", "q1", "t0", "dt", "s0", "ds", "end", "empty")

    def __init__(self, a, b):
        qa, _ra, ta, sa = a
        qb, rb, tb, sb = b
        self.end = (rb, tb, sb)
        self.empty = not len(qa)
        if not self.empty:
            self.q0 = qa
            self.q1 = np.where((np.sum(qa * qb, axis=1) < 0.0)[:, None], -qb, qb)
            self.t0, self.dt = ta, tb - ta
            self.s0, self.ds = sa, sb - sa

    def at(self, share):
        if share >= 1.0 or self.empty:
            return self.end
        q = self.q0 * (1.0 - share) + self.q1 * share   # nlerp, as _mix does
        q = q / np.linalg.norm(q, axis=1, keepdims=True)
        return matrix_from_quat(q), self.t0 + self.dt * share, self.s0 + self.ds * share


class _Pair:
    """_between for the steps from one sample to the next."""
    __slots__ = ("a", "b", "rigid", "holders", "anchors", "capsules", "spheres")

    def __init__(self, a, b):
        self.a, self.b = a, b
        self.rigid = _Lerp(a.rigid, b.rigid)
        self.holders = _Lerp(a.holders, b.holders) if len(b.holders[0]) else None
        self.anchors = b.anchors - a.anchors
        self.capsules = b.capsules - a.capsules
        self.spheres = b.spheres - a.spheres

    def at(self, share):
        a = self.a
        rigid_r, rigid_h, rigid_s = self.rigid.at(share)
        return _Step(a.anchors + self.anchors * share, rigid_r, rigid_h, rigid_s, a.capsules + self.capsules * share,
                     a.spheres + self.spheres * share, self.holders.at(share) if self.holders is not None else None)


def _in_order(layout, order, inverse):
    """A copy of `layout` with its bones in `order` (inverse: old index -> new). The derived arrays are moved as they
    are, not worked out again (the solver's numbers stay the same to the last bit)."""
    out = copy.copy(layout)
    parents = layout.parents[order]
    out.parents = np.where(parents >= 0, inverse[np.maximum(parents, 0)], -1)
    for name in ("roots", "lengths", "omega", "zeta", "gravity", "follow", "limits", "rest_gravity", "windows",
                 "anchors"):
        setattr(out, name, getattr(layout, name)[order])
    out.levels, start = [], 0
    for level in layout.levels:
        out.levels.append(np.arange(start, start + len(level)))
        start += len(level)
    out.ring_a, out.ring_b = inverse[layout.ring_a], inverse[layout.ring_b]
    return out


def _colliders_in_order(colliders, order, inverse):
    """A copy of `colliders` for a layout put in `order` (_in_order): the bone indices and per-bone gaps moved."""
    out = copy.copy(colliders)
    out.cap_bone = inverse[colliders.cap_bone]
    out.ball_bone = inverse[colliders.ball_bone]
    out.shells = []
    for shell in colliders.shells:
        moved = copy.copy(shell)
        moved.tip, moved.mid = shell.tip[order], shell.mid[order]
        moved.sample_bone = inverse[shell.sample_bone]
        out.shells.append(moved)
    return out


def _dot(a, b):
    return np.einsum("ni,ni->n", a, b)


def _rotate(r, v):
    """(N,3,3) @ (N,3) -> (N,3)."""
    return np.einsum("nij,nj->ni", r, v)


class Solver:
    """Steps a Layout through the frames (see the module docstring). rate: the scene's fps (or a Scene).

    One step: the dynamics of every bone in one vectorized pass (spring toward the animated direction, gravity as a
    change from rest, damping relative to the speed of the point the chain hangs from, the soft and the hard angle
    limit), then the bones are put back on their chains depth by depth (a bone's head is its parent's new tip), then
    the colliders push every bone at once and the chains are put together again (COLLIDE_ROUNDS times)."""

    _STATE = ("tips", "velocity", "dirs", "heads", "rigid_tips", "rigid_heads", "anchor_at", "contact", "resting",
              "rest_steps", "rest_normal", "ring_wait")

    def __init__(self, layout, rate, colliders=None, step_rate=STEP_RATE):
        colliders = colliders if colliders is not None else Colliders()
        # Inside, the bones are in level order (each level a slice: the level passes index views instead of gathering
        # and scattering, L-spring2); Pose.rigid comes and Output goes in the layout's order, nothing else changes.
        order = np.concatenate(layout.levels).astype(np.int64) if layout.count else np.zeros(0, dtype=np.int64)
        self._order = self._inverse = None
        if not np.array_equal(order, np.arange(layout.count)):
            self._order = order
            self._inverse = np.empty_like(order)
            self._inverse[order] = np.arange(len(order))
            layout = _in_order(layout, order, self._inverse)
            colliders = _colliders_in_order(colliders, order, self._inverse)
        self.layout = layout
        self.fps = timebase.fps(rate)
        self.step_rate = float(step_rate)
        self.dt = 1.0 / self.step_rate
        self.colliders = colliders
        count = layout.count
        self.tips = np.zeros((count, 3))
        self.velocity = np.zeros((count, 3))
        self.dirs = np.tile((0.0, 1.0, 0.0), (count, 1))   # each bone's simulated direction (world)
        self.heads = np.zeros((count, 3))
        self.rigid_tips = np.zeros((count, 3))
        self.rigid_heads = np.zeros((count, 3))
        roots = int(layout.roots.max()) + 1 if count and (layout.roots >= 0).any() else 0
        self.anchor_at = np.zeros((max(roots, 1), 3))
        self.contact = np.zeros(count, dtype=bool)
        self.resting = np.zeros(count, dtype=bool)   # R8: bones lying on another object (their limit widens)
        self.rest_steps = np.zeros(count, dtype=np.int64)   # R8: steps each stays resting without a new touch
        self.rest_normal = np.zeros((count, 3))   # R8: the face it rests on (outward)
        self.ring_wait = np.zeros(count, dtype=np.int64)   # R8: steps until its skirt ring holds it again
        self._ring_hold = max(int(round(RING_RELEASE_SECONDS * step_rate)), 1)
        self._obstacle_hit = None   # R8: bones another object pushed in this step (friction)
        self._rest_hold = max(int(round(RESTING_SECONDS * step_rate)), 1)
        self._culled = None   # (frame index, what _cull found) for the steps until the next sample
        self.clamped = np.zeros(count, dtype=bool)
        self.touched = np.zeros(count, dtype=bool)
        self._pulled = np.zeros((count, 3))   # W-04: each tip's follow-the-leader correction this step
        self.frame_index, self.frame, self.first, self._frame, self.fresh = 0, None, 0.0, None, False
        self._preroll_until = 0.0   # the bake's first frame: before it the pre-roll runs (start(until=...))
        self.steps = 0
        parents = layout.parents
        self._root_bones = np.flatnonzero(parents < 0)
        self._root_span = slice(0, len(self._root_bones))   # level 0 comes first (level order)
        self._chained = [(level[parents[level] >= 0], parents[level][parents[level] >= 0]) for level in layout.levels]
        self._chained = [(bones, owners) for bones, owners in self._chained if len(bones)]
        self._connected = None
        self._nonroot = np.flatnonzero(parents >= 0)
        self._level_plan = []   # _link_plan(): per level what _chain_up and _directions index
        omega = layout.omega
        self._omega2 = (omega * omega)[:, None]
        self._damping = (2.0 * layout.zeta * omega)[:, None]
        floor = (2.0 * math.pi * PREROLL_HZ) ** 2
        self._preroll_boost = np.maximum(self._omega2, floor) / np.maximum(self._omega2, 1e-12)
        self._gravity = layout.gravity[:, None]
        self._follow = layout.follow[:, None]
        self._cos_limit = np.cos(layout.limits)
        self._sin_limit = np.sin(layout.limits)
        self._soft = layout.limits * SOFT_LIMIT
        self._soft_span = np.maximum(layout.limits - self._soft, 1e-6)
        self._cos_soft = np.cos(self._soft)
        wide = np.maximum(layout.limits, OBSTACLE_LIMIT)
        self._cos_wide, self._sin_wide = np.cos(wide), np.sin(wide)
        col = self.colliders
        self._shell_rows = [np.flatnonzero(~np.isnan(shell.tip)) for shell in col.shells]

    # ---------------------------------------------------------- state: a partial re-bake continues from one (D-11)
    def state(self):
        out = {name: getattr(self, name).copy() for name in self._STATE}
        out.update(frame_index=self.frame_index, frame=self.frame, first=self.first, pose=self._frame,
                   fresh=self.fresh, connected=self._connected, preroll_until=self._preroll_until)
        return out

    def restore(self, state):
        for name in self._STATE:
            setattr(self, name, state[name].copy())
        self.frame_index, self.frame, self.first = state["frame_index"], state["frame"], state["first"]
        self._frame, self.fresh, self._connected = state["pose"], state["fresh"], state["connected"]
        self._preroll_until = state.get("preroll_until", self.first)
        self._culled = None
        if self._connected is not None:
            self._link_plan()

    # ---------------------------------------------------------- frames
    def start(self, pose, frame, until=None):
        """Settle on this pose (PREROLL_SECONDS held) and return its Output. The tips leave the pre-roll with the
        body's speed over the first step: the motion was going on before this pose (a walk from standing has a still
        first step, a shot cut into a dance has the dance's speed: no jolt at the first frame, SECONDARY-12).

        until: the bake's first frame, when this pose is the start of the second before it (sway_spring.Spring reads
        that second where the animation moves before the bake: a bake of the preview range, a re-bake from the middle
        of a walk) and the caller advances through it: the bones whose frames start at `until` are simulated in that
        second too, so the hair goes on with the motion it had."""
        self._frame, self.frame, self.first, self.frame_index = _Frame(pose, self._order), float(frame), float(frame), 0
        self._preroll_until = float(until) if until is not None else float(frame)
        step = _between(self._frame, self._frame, 1.0)
        self._links(step)
        rigid_axis = step.rigid_r[:, :, 1]
        length = self.layout.lengths * step.rigid_s
        self.heads = step.rigid_h.copy()
        self.dirs = rigid_axis.copy()
        self.tips = step.rigid_h + rigid_axis * length[:, None]
        self.rigid_tips = self.tips.copy()
        self.rigid_heads = step.rigid_h.copy()
        self.velocity[:] = 0.0
        self.contact[:] = False
        self.resting[:] = False
        self.rest_steps[:] = 0
        self.ring_wait[:] = 0
        if len(step.anchors):
            self.anchor_at[:len(step.anchors)] = step.anchors
        steps = int(round(PREROLL_SECONDS * self.step_rate))
        for index in range(steps):
            self._substep(step, self.frame, held=True, rounds=COLLIDE_ROUNDS if index == steps - 1 else BETWEEN_ROUNDS)
        self.fresh = True
        output = self._output()
        self.frame_done()
        return output

    def _links(self, step):
        """Which bones sit on their parent's tip (most) and, for the others, their head's offset (worked out once)."""
        heads, axis = step.rigid_h, step.rigid_r[:, :, 1]
        tips = heads + axis * (self.layout.lengths * step.rigid_s)[:, None]
        self._connected = []
        for bones, owners in self._chained:
            gap = np.linalg.norm(heads[bones] - tips[owners], axis=1)
            self._connected.append(gap < 1e-5 * np.maximum(step.rigid_s[bones], 1e-9))
        self._link_plan()

    def _link_plan(self):
        """The index arrays the chain passes use, from the links (_connected per level), worked out once: per level
        (bones, parents, all on their parent's tip, the bones off it, their parents, the on-tip mask), and all bones
        on (off) their parent's tip with their parents."""
        parents = self.layout.parents
        on = np.ones(self.layout.count, dtype=bool)
        plan = []
        for (bones, owners), connected in zip(self._chained, self._connected):
            on[bones] = connected
            span = slice(int(bones[0]), int(bones[-1]) + 1)   # the bones are in level order: one slice per level
            if span.stop - span.start != len(bones):
                raise ValueError("the solver's bones are not in level order")
            plan.append((span, owners, bool(connected.all()), bones[~connected], owners[~connected], connected,
                         bones))
        self._level_plan = plan
        nonroot = self._nonroot
        self._on = nonroot[on[nonroot]]
        self._on_parent = parents[self._on]
        self._off = nonroot[~on[nonroot]]
        self._off_parent = parents[self._off]
        ring = np.concatenate((self.layout.ring_a, self.layout.ring_b))
        self._ring_plan = self._subtree_plan(ring) if len(ring) else None

    def _subtree_plan(self, bones):
        """What _chain_up needs to put back together only `bones` and every bone below them (the others keep their
        heads and tips: their directions and parents did not change). The same sums per bone as the whole pass."""
        parents = self.layout.parents
        inside = np.zeros(self.layout.count, dtype=bool)
        inside[bones] = True
        for _span, owners, _all_on, _off, _off_owners, _on, level in self._level_plan:
            inside[level] |= inside[owners]
        levels = [(level[inside[level]], owners[inside[level]])
                  for _span, owners, _all_on, _off, _off_owners, _on, level in self._level_plan if inside[level].any()]
        on, off = self._on[inside[self._on]], self._off[inside[self._off]]
        roots = self._root_bones[inside[self._root_bones]]
        return roots, on, parents[on], off, parents[off], levels, np.flatnonzero(inside)

    def _clock(self, frame):
        """Fixed steps from the first frame to `frame` (fractions allowed), rounded half up: it never drifts."""
        return int(math.floor(timebase.time_at(frame, self.fps, self.first) * self.step_rate + 0.5))

    def advance(self, pose, frame):
        """Simulate from the previous pose to this one at `frame` (later; a fraction is a sub-frame sample) and return
        its Output. Clamp and contact flags gather until frame_done()."""
        if self._frame is None:
            return self.start(pose, frame)
        frame = float(frame)
        count = self._clock(frame) - self._clock(self.frame)
        before, after = self._frame, _Frame(pose, self._order)
        previous = self.frame
        if count <= 0:   # no step falls before this sample (a frame rate above the step rate)
            self._substep(_between(before, after, 1.0), frame, integrate=False, rounds=COLLIDE_ROUNDS)
        pair = _Pair(before, after) if count > 0 else None
        for index in range(1, count + 1):
            share = index / count
            # every collider round on the step that ends the sample (what gets keyed), one on the steps between
            self._substep(pair.at(share), previous + (frame - previous) * share,
                          rounds=COLLIDE_ROUNDS if index == count else BETWEEN_ROUNDS)
        self._frame, self.frame = after, frame
        self.frame_index += 1
        return self._output()

    def frame_done(self):
        """Clear the clamp and contact flags (after reading the Output of a whole frame)."""
        self.clamped[:] = False
        self.touched[:] = False

    # ---------------------------------------------------------- one step
    def _chain_up(self, rigid_h, rigid_axis, dirs, length, plan=None):
        """Heads and tips of every bone from the directions: a root bone's head is where the body puts it, any other
        bone's head its parent's new tip (or, off the tip, the head's animated offset turned with the parent).
        plan: a _subtree_plan, to redo only those bones (the skirt after its rings)."""
        heads = self.heads
        if plan is not None:
            roots, on, on_parent, off, off_parent, levels, every = plan
            steps = np.empty_like(heads)
            steps[on] = dirs[on_parent] * length[on_parent][:, None]
            if len(off):
                turn = swing(rigid_axis[off_parent], dirs[off_parent])
                steps[off] = _rotate(turn, rigid_h[off] - rigid_h[off_parent])
            heads[roots] = rigid_h[roots]
            for bones, owners in levels:
                heads[bones] = heads[owners] + steps[bones]
            self.tips[every] = heads[every] + dirs[every] * length[every][:, None]
            return
        roots = self._root_span
        # every bone's step from its parent's head, all at once (PERF-V2, L-spring2: the per-level version was a
        # quarter of a bake): the parent's bone, or for a head off the parent's tip its offset turned with the parent
        steps = np.empty_like(heads)
        steps[roots] = 0.0
        on, on_parent = self._on, self._on_parent
        steps[on] = dirs[on_parent] * length[on_parent][:, None]
        off, off_parent = self._off, self._off_parent
        if len(off):
            turn = swing(rigid_axis[off_parent], dirs[off_parent])
            steps[off] = _rotate(turn, rigid_h[off] - rigid_h[off_parent])
        heads[roots] = rigid_h[roots]
        # level by level (a (B,B) path matrix product instead was slower: numpy's BLAS on these small arrays)
        for span, owners, _all_on, _off, _off_owners, _on, _bones in self._level_plan:
            heads[span] = heads[owners] + steps[span]
        np.add(heads, dirs * length[:, None], out=self.tips)

    def _substep(self, step, frame, held=False, integrate=True, rounds=COLLIDE_ROUNDS):
        """One step of dt. held: the pre-roll (the pose does not move). integrate False: no dynamics (a sample with
        no step before it), the bones only follow their chains."""
        dt = self.dt
        rigid_r, rigid_h, scale = step.rigid_r, step.rigid_h, step.rigid_s
        rigid_axis = rigid_r[:, :, 1]
        length = self.layout.lengths * scale
        rigid_tip = rigid_h + rigid_axis * length[:, None]
        # the body's own speed at each tip (contacts and the angle limit are relative to it)
        carry = None
        if held:
            body_speed = np.zeros_like(rigid_tip)
        else:
            body_speed = (rigid_tip - self.rigid_tips) / dt
            speed = np.sqrt(_dot(body_speed, body_speed))
            fast = speed > CARRY_SPEED
            if fast.any():   # a cut or a CONSTANT key: the part above CARRY_SPEED carries the tip without speed
                keep = (CARRY_SPEED / speed[fast])[:, None]
                carry = (fast, body_speed[fast] * (1.0 - keep) * dt)
                body_speed[fast] *= keep
        self.rigid_tips = rigid_tip
        # The speed of the point each chain hangs from (the head's pivot for hair, the hips for a skirt), its turning
        # left out: the drag is relative to it, so a body travelling or swaying drags nothing (SECONDARY-01), while a
        # head turn is resisted by the hair's inertia (it lags, then catches up); `follow` blends in the bone's own
        # animated speed for parts that move with the head (bangs).
        anchors = step.anchors
        if held or not len(anchors):
            anchor_speed = np.zeros_like(self.anchor_at)
        else:
            anchor_speed = np.zeros_like(self.anchor_at)
            anchor_speed[:len(anchors)] = (anchors - self.anchor_at[:len(anchors)]) / dt
            fast = np.sqrt(_dot(anchor_speed, anchor_speed))
            over_speed = fast > CARRY_SPEED
            if over_speed.any():
                anchor_speed[over_speed] *= (CARRY_SPEED / fast[over_speed])[:, None]
            self.anchor_at[:len(anchors)] = anchors
        p, v = self.tips.copy(), self.velocity
        if carry is not None:
            p[carry[0]] += carry[1]   # moved with the body: no speed from it
        if self.fresh and not held:   # the motion was going on before the first frame
            v = body_speed.copy()
        # the heads this step, predicted from how the body moves them (the chains are put together below)
        heads = self.heads + (rigid_h - self.rigid_heads)
        self.rigid_heads = rigid_h.copy()
        if integrate:
            goal = heads + rigid_axis * length[:, None]   # where the body puts the tip at the end of the step
            # gravity only as the change from the rest orientation (the modelled shape holds the rest sag)
            built_in = _rotate(rigid_r, self.layout.rest_gravity)
            gravity = self._gravity * (_DOWN - built_in)
            w2, c = self._omega2, self._damping
            if held:
                # the pre-roll only has to find where the first pose leaves each bone: every bone at least PREROLL_HZ
                # and critically damped, its gravity scaled with its spring (the same rest), so even a 0.5 Hz strand is
                # settled after PREROLL_SECONDS instead of still swinging into the first frames (SECONDARY-12)
                boost = self._preroll_boost
                w2, gravity = w2 * boost, gravity * boost
                c = np.maximum(c * np.sqrt(boost), 2.0 * np.sqrt(w2))
            # the soft limit: past SOFT_LIMIT of its angle limit a bone's spring stiffens (and damps)
            cosine = _dot(self.dirs, rigid_axis)
            deep = (cosine < self._cos_soft) & ~self.resting   # R8: no spring pressing a resting bone into a seat
            if deep.any():
                bend = np.arccos(np.clip(cosine[deep], -1.0, 1.0))
                extra = np.ones(len(cosine))
                extra[deep] = 1.0 + SOFT_GAIN * np.minimum((bend - self._soft[deep]) / self._soft_span[deep],
                                                           1.0) ** 2
                w2 = w2 * extra[:, None]
                c = c * np.sqrt(extra)[:, None]
                soft = (np.flatnonzero(deep), extra[deep])
            else:
                soft = None
            reference = anchor_speed[self.layout.anchors]
            reference = reference + self._follow * (body_speed - reference)
            # `goal` is at the end of the step and `p` at its start: what the chain's reference moves in the step
            # comes off the target (Galilean). Without it a body moving at a steady speed pulled every tip ahead by
            # speed x dt, a forward lean of bangs and short locks on a walk (9 degrees, SECONDARY-01, L-spring2); a
            # head turn keeps its target at the end of the step (the strands' lag and overshoot as tuned)
            goal = goal - reference * dt
            v_new = (v + dt * (w2 * (goal - p) + gravity + c * reference)) / (1.0 + c * dt)
            if soft is not None:
                _soft_return(v_new, soft, w2, self.dirs, rigid_axis, cosine, body_speed, dt)
            moved = p + v_new * dt
            if self.resting.any():
                # R8: static friction. A bone resting on another object stays where it lies while its pull goes into
                # that object; it only lifts off. (Its spring pulls it towards where it hangs, through the seat: it
                # crept to the seat's edge, fell over it and was put back, again and again: a shimmering skirt.)
                held_rows = np.flatnonzero(self.resting)
                into = _dot(moved[held_rows] - p[held_rows], self.rest_normal[held_rows]) < 0.0
                held_rows = held_rows[into]
                moved[held_rows] = p[held_rows] + body_speed[held_rows] * dt
                self.rest_steps[held_rows] = self._rest_hold + 1   # still pressed onto it: still resting
        else:
            moved = p
        # directions, then the bones back on their chains depth by depth
        dirs = self._directions(moved, rigid_h, rigid_axis, length, held, pulled=True)
        if len(self.layout.ring_a):
            self._rings(rigid_h, rigid_axis, dirs, length, scale)
        normal = None
        if self.colliders and rounds:
            normal = self._collide(step, dirs, rigid_r, rigid_h, rigid_axis, length, scale, rounds)
        else:
            self._chain_up(rigid_h, rigid_axis, dirs, length)
        new_tip = self.tips
        v_out = (new_tip - p) / dt if integrate else v
        on = self._on
        if integrate and FTL_DAMPING > 0.0 and len(on):
            # only the chain's own pull (the colliders and the limits push the child, not the parent), and only of
            # bones that hang on their parent's tip (a PMX weight bone 錘 sits elsewhere and pulls on nothing). Not
            # where either bone touches the body: a child pressed into the chest is pulled out of it, and that pull
            # handed to its parent drove the parent into the chest (B-24 bend: 27 mm deep instead of under 10)
            share = np.full(len(on), FTL_DAMPING)
            if normal is not None:
                contact = _dot(normal, normal) > 0.25
                share[contact[on] | contact[self._on_parent]] = 0.0
            np.add.at(v_out, self._on_parent, -share[:, None] * self._pulled[on] / dt)
        if self._over is not None:
            over, side = self._over
            outward = np.maximum(_dot(v_out[over] - body_speed[over], side), 0.0)
            v_out[over] -= side * outward[:, None]   # the limit stops a bone like a wall
        if normal is not None:
            touching = _dot(normal, normal) > 0.25
            if touching.any():
                # no bounce off the skin and no pressing into it: drop the speed along the contact normal
                n = normal[touching]
                relative = v_out[touching] - body_speed[touching]
                v_out[touching] -= n * _dot(relative, n)[:, None]
                if not held:
                    self.touched[touching] = True
        hit = self._obstacle_hit
        if hit is not None and hit.any():   # R8: cloth on a seat grips it instead of sliding to and fro
            v_out[hit] = body_speed[hit] + (v_out[hit] - body_speed[hit]) * (1.0 - OBSTACLE_FRICTION)
        windows = self.layout.windows
        early = frame + 1e-6 < windows[:, 0]
        if frame + 1e-6 < self._preroll_until:   # the second before the bake's first frame (start(until=...)):
            early &= windows[:, 0] > self._preroll_until + 1e-6   # the bones baked from that frame are simulated
        off = early | (frame - 1e-6 > windows[:, 1])
        if off.any():   # outside its frames a bone follows its target
            self.dirs[off] = rigid_axis[off]
            self._chain_up(rigid_h, rigid_axis, self.dirs, length)
            v_out[off] = body_speed[off]
        self.velocity = v_out
        if not held and integrate:
            self.fresh = False
        self.steps += 1

    def _directions(self, moved, rigid_h, rigid_axis, length, held, pulled=False):
        """Each bone's direction toward its moved tip from its (new) head, depth by depth, within the angle limit
        around its animated direction (a chain cannot curl further than its limit from where the body puts it)."""
        heads, tips, dirs = self.heads, self.tips, self.dirs
        self._over = None
        flagged_over, flagged_side = [], []
        resting_any = bool(self.resting.any())   # R8: a resting bone has the wide limit
        cos_limits, sin_limits = self._cos_limit, self._sin_limit

        pull = self._pulled if pulled else None   # W-04: how far each tip is pulled onto its head's new place

        def place(span, bones, head):
            # span: the level's slice (views, no gathering); bones: its indices (only for the bones at the limit)
            direction, _length = _unit(moved[span] - head)
            if pull is not None:
                pull[span] = head + direction * length[span][:, None] - moved[span]
            # contiguous: einsum sums a strided view in another order (the last bit moves, and at the limit a skirt
            # bone of Changli then took another path by frame 68)
            axis = np.ascontiguousarray(rigid_axis[span])
            cosine = _dot(direction, axis)
            if resting_any:
                resting = self.resting[span]
                cos_limit = np.where(resting, self._cos_wide[span], cos_limits[span])
            else:
                cos_limit = cos_limits[span]
            over = cosine < cos_limit
            if over.any():
                if resting_any:
                    sin_limit = np.where(resting, self._sin_wide[span], sin_limits[span])
                else:
                    sin_limit = sin_limits[span]
                side, _l = _unit(direction[over] - axis[over] * cosine[over][:, None])
                direction[over] = axis[over] * cos_limit[over][:, None] + side * sin_limit[over][:, None]
                flagged_over.append(bones[over])
                flagged_side.append(side)
            dirs[span] = direction
            heads[span] = head
            tips[span] = head + direction * length[span][:, None]

        roots = self._root_span
        place(roots, self._root_bones, rigid_h[roots])
        for span, owners, all_on, off_bones, off_owners, connected, bones in self._level_plan:
            if all_on:
                place(span, bones, tips[owners])
            else:
                head = np.empty((len(bones), 3))
                head[connected] = tips[owners[connected]]
                turn = swing(rigid_axis[off_owners], dirs[off_owners])
                head[~connected] = heads[off_owners] + _rotate(turn, rigid_h[off_bones] - rigid_h[off_owners])
                place(span, bones, head)
        if flagged_over:
            over = np.concatenate(flagged_over)
            mask = np.zeros(len(dirs), dtype=bool)
            mask[over] = True
            side = np.zeros((len(dirs), 3))
            side[over] = np.concatenate(flagged_side)
            self._over = (mask, side[mask])
            if not held:
                self.clamped[mask] = True
        return dirs

    # ---------------------------------------------------------- skirts: neighbours keep their spacing (Q-11)
    def _rings(self, rigid_h, rigid_axis, dirs, length, scale):
        """Keep the tips of neighbouring skirt chains within RING_SLACK of their rest distance (a skirt is cloth
        between its bones: its panels neither splay apart nor pile up), RING_ROUNDS times, each tip moved half the
        excess towards (or away from) its neighbour; the chains are put back together after each round."""
        layout = self.layout
        a, b = layout.ring_a, layout.ring_b
        # R8: the spacing the body gives them now (their animated tips), not the rest one: chains that follow a raised
        # thigh (Skirt Follows Legs) spread over the lap, and rings kept at rest spacing crumpled the skirt there
        rest = np.linalg.norm(self.rigid_tips[b] - self.rigid_tips[a], axis=1)
        rest = np.where(rest > 1e-9, rest, layout.ring_rest * scale[a])
        low, high = rest * (1.0 - RING_SLACK), rest * (1.0 + RING_SLACK)
        # R8: a pair with a tip resting on another object is left to it (the seat holds the cloth; pulling the free
        # neighbour towards a spacing the seat does not allow lifted it and dropped it again: a saw-tooth)
        waiting = self.ring_wait > 0
        free = ~(waiting[a] | waiting[b]) if waiting.any() else None
        for _round in range(RING_ROUNDS):
            tips, heads = self.tips, self.heads
            gap = tips[b] - tips[a]
            distance = np.linalg.norm(gap, axis=1)
            target = np.clip(distance, low, high)
            off = np.abs(distance - target) > 1e-6
            if free is not None:
                off &= free
            if not off.any():
                break
            step = ((gap[off] / np.maximum(distance[off], 1e-12)[:, None])
                    * ((distance[off] - target[off]) / 2.0)[:, None])
            move = np.zeros_like(tips)
            np.add.at(move, a[off], step)
            np.add.at(move, b[off], -step)
            moved = np.flatnonzero(_dot(move, move) > 0.0)
            dirs[moved] = _unit(tips[moved] + move[moved] - heads[moved])[0]
            self._chain_up(rigid_h, rigid_axis, dirs, length, self._ring_plan)   # only the skirt changed

    # ---------------------------------------------------------- collisions (every bone at once)
    def _cull(self, step, dirs, rigid_r, length, scale):
        """Which collider pairs and shell points can be reached before the next sample: those within CULL_REACH (plus
        what they keep) of their collider now. Worked out on the first step after each sample; the steps until the
        next sample test only these (a strand moves a few centimetres relative to the body within one frame)."""
        col = self.colliders
        heads, tips = self.heads, self.tips
        middle = heads + dirs * (0.5 * length)[:, None]
        reach = CULL_REACH * float(np.median(scale)) if len(scale) else CULL_REACH
        out = {"caps": None, "balls": None, "shells": [], "obstacles": None}
        if col.obstacles is not None:   # R8: a whole bone is cast, so it counts from its head
            out["obstacles"] = col.obstacles.near(heads, tips, reach)
        if len(col.cap_bone):
            rows = col.cap_bone
            seg = step.capsules[col.cap_index]
            a, ab = seg[:, 0], seg[:, 1] - seg[:, 0]
            near = np.zeros(len(rows), dtype=bool)
            for points in (tips[rows], middle[rows]):
                t = np.clip(_dot(points - a, ab) / np.maximum(_dot(ab, ab), 1e-12), 0.0, 1.0)
                near |= np.linalg.norm(points - (a + ab * t[:, None]), axis=1) < col.cap_radius * scale[rows] + reach
            out["caps"] = np.flatnonzero(near)
        if len(col.ball_bone):
            rows = col.ball_bone
            centre = step.spheres[col.ball_index]
            gap = np.minimum(np.linalg.norm(tips[rows] - centre, axis=1), np.linalg.norm(middle[rows] - centre, axis=1))
            out["balls"] = np.flatnonzero(gap < col.ball_radius * scale[rows] + reach)
        holders = step.holders
        for which, shell in enumerate(col.shells):
            if holders is None:
                out["shells"].append(None)
                continue
            hr, ht, hs = holders[0][shell.holder], holders[1][shell.holder], float(holders[2][shell.holder])
            rows = self._shell_rows[which]
            owners = shell.sample_bone
            points = [tips[rows], middle[rows]]
            keeps = [shell.tip[rows], shell.mid[rows]]
            if len(owners):
                points.append(heads[owners] + _rotate(rigid_r[owners], shell.sample_offset * scale[owners][:, None]))
                keeps.append(shell.sample_keep)
            local = ((np.concatenate(points) - ht) @ hr) / hs
            near = shell.depth.near(local, np.concatenate(keeps), reach / hs)
            count = len(rows)
            near_rows = np.flatnonzero(near[:count] | near[count:2 * count])
            out["shells"].append(self._shell_plan(which, shell, near_rows, np.flatnonzero(near[2 * count:])))
        return out

    def _shell_plan(self, which, shell, near_rows, near_samples):
        """What _collide tests of a shell until the next sample, worked out once per sample (L-spring2): (strand
        rows, mesh points' bones, those bones once each and every point's slot among them, the points' rest offsets,
        every point's gap kept, the levers of the tips and middles, every point's bone), or None: nothing is near."""
        if not len(near_rows) and not len(near_samples):
            return None
        rows = self._shell_rows[which][near_rows]
        owners = shell.sample_bone[near_samples]
        keeps, owner = [shell.tip[rows], shell.mid[rows]], [rows, rows]
        bones = slot = None
        if len(owners):
            bones, slot = np.unique(owners, return_inverse=True)
            keeps.append(shell.sample_keep[near_samples])
            owner.append(owners)
        levers = np.concatenate((np.ones(len(rows)), np.full(len(rows), 2.0)))
        return (rows, owners, bones, slot, shell.sample_offset[near_samples], np.concatenate(keeps), levers,
                np.concatenate(owner))

    def _collide(self, step, dirs, rigid_r, rigid_h, rigid_axis, length, scale, rounds=COLLIDE_ROUNDS):
        """Push the bones off every collider: the largest push per bone wins (not their sum), capsules, spheres and
        shells together, COLLIDE_ROUNDS rounds, the chains put back together after each. Only what _cull found near
        is tested. Returns the contact normals (zero: no contact)."""
        col = self.colliders
        count = len(dirs)
        before = self.contact
        normal = np.zeros((count, 3))
        holders = step.holders
        if self._culled is None or self._culled[0] != self.frame_index:
            self._culled = (self.frame_index, self._cull(step, dirs, rigid_r, length, scale))
        active = self._culled[1]
        # what stays the same over the rounds of this step, worked out once (L-spring2)
        half = (0.5 * length)[:, None]
        caps = None
        pick = active["caps"]
        if pick is not None and len(pick):
            rows = col.cap_bone[pick]
            seg = step.capsules[col.cap_index[pick]]
            a = seg[:, 0]
            ab = seg[:, 1] - a
            radius = col.cap_radius[pick] * scale[rows]
            caps = (rows, a, ab, np.maximum(_dot(ab, ab), 1e-12), radius, radius - _PUSH_MIN, radius + HYSTERESIS,
                    before[rows])
        balls = None
        pick = active["balls"]
        if pick is not None and len(pick):
            rows = col.ball_bone[pick]
            radius = col.ball_radius[pick] * scale[rows]
            balls = (rows, step.spheres[col.ball_index[pick]], radius, before[rows])
        shells = []
        if holders is not None and col.shells:
            h_rot, h_t, h_s = holders
            for which, shell in enumerate(col.shells):
                plan = active["shells"][which]
                if plan is None:
                    continue
                rows, owners, bones, slot, rest_offsets, keeps, levers, owner = plan
                hr, ht, hs = h_rot[shell.holder], h_t[shell.holder], float(h_s[shell.holder])
                samples = None
                if len(owners):
                    samples = (rigid_axis[bones], rigid_r[bones], rest_offsets * scale[owners][:, None],
                               length[owners])
                shells.append((shell, rows, owners, bones, slot, samples, keeps, levers, owner, before[owner],
                               keeps + HYSTERESIS / hs, (_PUSH_MIN / hs) ** 2, hr, ht, hs,
                               shell.depth.centre @ hr.T * hs + ht))
        for _round in range(rounds):
            heads, tips = self.heads, self.tips
            middle = heads + dirs * half
            rows_out, moves_out = [], []
            held = np.zeros((count, 3))   # in the hysteresis band: in contact, not pushed
            if caps is not None:
                rows, a, ab, ab2, radius, inner, outer, was = caps
                at = tips[rows]
                t = np.clip(_dot(at - a, ab) / ab2, 0.0, 1.0)
                closest = a + ab * t[:, None]
                away, dist = _unit(at - closest)
                inside = dist < inner
                if inside.any():
                    rows_out.append(rows[inside])
                    moves_out.append((closest + away * radius[:, None] - at)[inside])
                band = ~inside & (dist < outer) & was
                held[rows[band]] = away[band]
            if balls is not None:
                rows, centre, radius, was = balls
                for points, lever in ((tips[rows], 1.0), (middle[rows], 2.0)):
                    away, dist = _unit(points - centre)
                    inside = dist < radius - _PUSH_MIN
                    if inside.any():
                        rows_out.append(rows[inside])
                        moves_out.append(((centre + away * radius[:, None] - points) * lever)[inside])
                    band = ~inside & (dist < radius + HYSTERESIS) & was
                    held[rows[band]] = away[band]
            for (shell, rows, owners, bones, slot, samples, keeps, levers, owner, was, banded, least, hr, ht, hs,
                 centre) in shells:
                # one lookup per shell: the tips, the middles and the mesh points together
                points = [tips[rows], middle[rows]]
                if samples is not None:
                    axis, animated, rest_offsets, span = samples
                    # the bone's frame as animated, swung to where it points now (once per bone, not per point)
                    turned = (swing(axis, dirs[bones]) @ animated)[slot]
                    offsets = _rotate(turned, rest_offsets)
                    points.append(heads[owners] + offsets)
                    # a point nearer the pivot moves less when the bone turns: move the tip further (2x at most)
                    levers = np.concatenate((levers, span / np.maximum(np.linalg.norm(offsets, axis=1), span * 0.5)))
                points = np.concatenate(points)
                moves, clearance = shell.depth.push(((points - ht) @ hr) / hs, keeps, clearance=True)
                moving = _dot(moves, moves) > least
                if moving.any():
                    rows_out.append(owner[moving])
                    moves_out.append((moves[moving] @ hr.T) * hs * levers[moving][:, None])
                band = ~moving & was & (clearance < banded)
                if band.any():
                    held[owner[band]] = _unit(points[band] - centre)[0]
            free = _dot(held, held) > 0.25
            normal[free] = held[free]
            if not rows_out:
                break
            rows = np.concatenate(rows_out)
            moves = np.concatenate(moves_out)
            order = np.argsort(_dot(moves, moves), kind="stable")
            best = np.zeros((count, 3))
            best[rows[order]] = moves[order]   # assigned in rising size: the largest move per bone stays
            pushed = _dot(best, best) > 1e-14
            normal[pushed] = _unit(best[pushed])[0]
            # part of the push per round: a hit spreads over a couple of steps (a few ms) instead of one, which is
            # what kept a lock resting on the skin from shaking (B-25)
            dirs[pushed] = _unit(tips[pushed] + best[pushed] * RELAX - heads[pushed])[0]
            self._chain_up(rigid_h, rigid_axis, dirs, length)
        picked = active.get("obstacles")
        self.rest_steps = np.maximum(self.rest_steps - 1, 0)
        self._obstacle_hit = None
        if picked is not None and len(picked):
            hit, pushed = self._obstacles(picked, dirs, rigid_h, rigid_axis, length)
            normal[hit] = pushed[hit]
            self.rest_steps[hit] = self._rest_hold
            self.rest_normal[hit] = pushed[hit]
            self._obstacle_hit = hit
        self.resting[:] = self.rest_steps > 0
        self.ring_wait = np.where(self.resting, self._ring_hold, np.maximum(self.ring_wait - 1, 0))
        if self.ring_wait.any():
            for bones, owners in self._chained:   # what hangs below a resting bone waits with it
                self.ring_wait[bones] = np.maximum(self.ring_wait[bones], self.ring_wait[owners])
        self.contact = _dot(normal, normal) > 0.25
        return normal

    def _obstacles(self, rows, dirs, rigid_h, rigid_axis, length):
        """R8: other objects, after the body. Level by level from the chains' roots (a bone's head is its parent's
        pushed tip), each bone that goes into a surface is turned back out of it all the way. Returns (resting (B,)
        bool, normals (B,3))."""
        count = len(dirs)
        resting = np.zeros(count, dtype=bool)
        normals = np.zeros((count, 3))
        picked = np.zeros(count, dtype=bool)
        picked[rows] = True
        obstacles = self.colliders.obstacles
        for level in self.layout.levels:
            bones = level[picked[level]]
            if not len(bones):
                continue
            hit, moves, faces = obstacles.push(self.heads[bones], self.tips[bones])
            if not hit.any():
                continue
            moved = bones[hit]
            dirs[moved] = _unit(self.tips[moved] + moves[hit] - self.heads[moved])[0]
            resting[moved] = True
            normals[moved] = faces[hit]
            self._chain_up(rigid_h, rigid_axis, dirs, length)
        return resting, normals

    # ---------------------------------------------------------- results
    def _output(self):
        """Simulated rotations (each bone's target frame, its animated pose on its simulated parent, swung to where it
        points) and the deltas from those targets."""
        step = _between(self._frame, self._frame, 1.0)
        rigid_r = step.rigid_r
        count = self.layout.count
        rot = np.empty((count, 3, 3))
        target = np.empty((count, 3, 3))
        roots = self._root_span
        target[roots] = rigid_r[roots]
        rot[roots] = swing(rigid_r[roots][:, :, 1], self.dirs[roots]) @ rigid_r[roots]
        for span, owners, _all_on, _off, _off_owners, _on, _bones in self._level_plan:
            local = rigid_r[owners].transpose(0, 2, 1) @ rigid_r[span]
            target[span] = rot[owners] @ local
            rot[span] = swing(target[span][:, :, 1], self.dirs[span]) @ target[span]
        local, _length = _unit(_rotate(target.transpose(0, 2, 1), self.dirs))
        out = Output(rot, self.heads.copy(), self.tips.copy(), delta_quaternions(local), self.clamped.copy(),
                     self.touched.copy())
        if self._inverse is not None:   # back to the layout's order
            out = Output(*(value[self._inverse] for value in out))
        return out
