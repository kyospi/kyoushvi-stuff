# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Chest Bounce: the chest bounces after the body like a soft mass on a spring (Kyoushvi, 16-17 Nov 2026).

The chest is a mass on a lightly damped spring (3 Hz) behind the body: when the body moves, the chest lags,
then bounces back past where it rests two or three times, each bounce about half the one before, and
settles. What is keyed on the breast controls is a shift (mostly up and down, less sideways and forward,
in the rig's axes, so every rig moves the same way whatever its bones point at) and a small tilt, so the
tip lags more than the base. Strength scales the shift, which eases into a limit instead of stopping hard:
2.4 % of the hip height at Strength 1 (about 2.2 cm), 4.8 % at Strength 3.
Before 17 Nov 2026 the chest only turned, eased into 15 degrees and at most 3 degrees a frame: Strength 3
looked like Strength 1 (Kyoushvi: "di strength 3 tidak terasa"), a dance swung it once and stopped instead
of bouncing, and on some rigs the turn hardly moved the mesh (Endfield: 0.1 cm).
After a walk or an idle is made (and with the Make Chest button for any animation) the spring follows the
rig's own animation, frame by frame; a Beat Bounce layer is left out. Only the keys it wrote are cleared
again (each control remembers the frame ranges it baked); the user's own chest keys elsewhere stay.
Beat Bounce: the same spring is driven by the bounce's own body motion (worked out from the bounce, not from
the scene) from long before the first frame, so it bounces the same way after every dip and stays on the
beat (`beat_samples`). Its keys go into the bounce's layer, so the bounce's Strength and Clear apply to it.
Controls: Rigify `breast.L/R` (WuWa, Endfield FBX, NTE); on PMX models the MMD chest bones under the spine.
Spec: docs/kyoushvi/specs/F2.8.md.

Q-13 (safety and variety, spec docs/kyoushvi/specs/Q-13.md):
- Stretch cap: on a character with a breast-weighted mesh the shift is also kept small enough that no edge weighted
  to a chest control stretches or shrinks more than MAX_STRETCH (the row's 12 %). The mesh is read from its data
  and vertex weights, with Blender's own skinning sum (never an evaluated mesh); the cap depends on the direction
  the chest moves in. A rig without such a mesh keeps the limit of before.
- Softness (per character, 0..1): the spring rings at 4 Hz (firm) to 2 Hz (soft); 0.5 = 3 Hz, the bounce before.
- Detune: the left side answers the body DETUNE / 2 frames early and the right side as much late, so the two
  sides' peaks are DETUNE frames apart at any frame rate and Softness instead of moving as mirror images.
- Keys go through the key ledger (keyops feature FEATURE): the user's keys a bake covers come back on Clear.
"""
import json
import math

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Quaternion, Vector

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.anim_utils import action_fcurves, write_euler_keys, write_location_keys, write_rotation_keys
from setup_wizard.kyoushvi import character, character_profile, keyops, registry

_TAG = "ky_chest"
_TAIL_TAG = "ky_chest_tail"   # [[end, last], ...]: frames Make Chest keyed after a range's end, so the chest settles
_FREQUENCY = 3.0          # Hz the chest bounces at
_DAMPING_RATIO = 0.15     # light: after a hit two or three bounces are seen, each under half the one before; a
                          # walk stepping at the spring's own pace (3 steps a second) rings it up about 3 times
_SUBSTEPS = 4             # spring steps per frame
_LEVER = 0.10             # m: the chest's mass sits this far in front of the control's head
_GAIN = (0.4, 0.3, 1.0)   # how much of the lag is shown along the rig's side, front and up axes: mostly up and
                          # down, as a chest bounces
GAIN = 1.0                # Strength 1: the lag as the spring gives it (more would also exaggerate the body's own
                          # jolts: the chest then jumped up to 3.5 cm in one frame)
LIMIT = (0.024, 0.012)    # share of the hip height the chest never moves past: at Strength 1 (about 2.2 cm), and
                          # more per Strength above 1 (Strength 3: about 4.4 cm), so a strong motion that reaches the
                          # limit at Strength 1 still moves further at 3
_SHIFT_KNEE = 0.6         # below this share of the limit the shift is used as it is; above, it eases in
_TILT = 0.4               # radians the tip turns per (shift across the bone / _LEVER): the tip lags more than the base
MAX_TILT = math.radians(15.0)  # (the limit on the shift keeps the tilt under about 11 degrees anyway)
_TILT_KNEE = math.radians(12.0)
_ENVELOPE = 0.35          # s: the limit turns a whole bounce down evenly, starting this long before its largest
                          # shift, never flattening its peaks: clipped per frame, a strong walk flipped the chest
                          # 7 cm in two frames
_RELEASE = 1.5            # s: after a big shift the limit lets go this slowly, so the bounces after it still get
                          # smaller (letting go at once kept a landed jump jiggling at full size for a second)
_SMOOTH = 0.025           # s: jolts of the body shorter than this (a heel strike) are smoothed out before the
                          # spring; Strength multiplies the lag, and a jolt in it made the chest jump 5 cm in a frame
_SETTLE = 1.0             # s simulated before the range, so the first frame starts at rest
_TAIL = 1.5               # s Make Chest goes on after the range, so a motion that ends on the last frame (a jump
                          # landing) still bounces and settles (Kyoushvi, 17 Nov 2026: a 15-frame jump froze the chest)
_FADE = 0.3               # s at the end of that tail over which the chest comes to rest exactly
_BEAT_SETTLE = 3.0        # s of bouncing simulated before a Beat Bounce's first frame: every dip then bounces alike
_PMX_CHEST = character_profile.PMX_CHEST_BONE
_SPINE = character_profile.CHEST_PARENT_BONE
_BEAT_CACHE = {}          # the spring's lags for a bounce, so Strength changes do not simulate again
FEATURE = "chest"         # keyops feature of the keys Chest Bounce writes in the rig's own action
SOFTNESS_HZ = (4.0, 2.0)  # Softness 0 (firm) and 1 (soft): how many times a second the chest bounces
SOFTNESS_DEFAULT = 0.5    # 3 Hz: the bounce before Softness existed (_FREQUENCY)
DETUNE = 0.75             # frames between the two sides' peaks (Q-13: 0.5-1 frame)
MAX_STRETCH = 0.115       # largest share an edge weighted to the chest may stretch or shrink by: the row's 12 %, with
                          # room for the body's own bending, which the cap (worked out at rest) does not see
_SHORT_EDGE = 1e-4        # m: edges shorter than this are not measured (a relative change on them is noise)
_CAP_DIRECTIONS = 162     # directions (control space) the cap is worked out for, once per character
_CAP_NEAREST = 3          # a frame takes the smallest cap of this many nearest directions
_FOLLOW = {"COPY_TRANSFORMS", "COPY_LOCATION", "COPY_ROTATION", "CHILD_OF", "ARMATURE", "TRANSFORM"}
_MESH_CACHE = {}          # character -> the chest sides' edges and caps (see _mesh_model)


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def chest_bones(rig):
    """The two bones that move the chest, or []."""
    bones = rig.pose.bones
    if all(name in bones for name in character_profile.CHEST_BONES):
        return [bones[name] for name in character_profile.CHEST_BONES]
    found = sorted((b for b in bones if _PMX_CHEST.search(b.name) and b.bone.use_deform and b.parent is not None
                    and _SPINE.search(b.parent.name)), key=lambda b: b.name)
    return found[:2] if len(found) >= 2 else []


def _scene_of(rig):
    """The scene the rig is made in: the window's when the rig is in it, else the first scene that holds it."""
    scene = getattr(bpy.context, "scene", None)
    if scene is not None and rig.name in scene.objects:
        return scene
    return rig.users_scene[0] if rig.users_scene else scene


def _rest_offset(bone):
    return bone.parent.bone.matrix_local.inverted() @ bone.bone.matrix_local


def body_size(rig):
    """The hip height in rig space (the torso control's height): the chest's limit is measured against it."""
    torso = rig.pose.bones.get("torso")
    if torso is not None and torso.bone.head_local.z > 0.1:
        return torso.bone.head_local.z
    return max((b.head_local.z for b in rig.data.bones), default=1.8) * 0.5


def soft_limit(value, knee=_TILT_KNEE, top=MAX_TILT):
    """`value` up to `knee` as it is, then easing smoothly toward `top` without ever reaching it (no hard stop
    where the motion would suddenly flatten)."""
    if value <= knee:
        return value
    return knee + (top - knee) * math.tanh((value - knee) / (top - knee))


# ---------------------------------------------------------------- the spring
def _anchor(base):
    """Rig-space point where the chest's mass rests, for the control's unposed frame `base` (4x4)."""
    aim = (base.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    return base.translation + aim * _LEVER


def frequency_for(softness):
    """Hz the chest bounces at for a Softness (0 firm .. 1 soft)."""
    softness = min(1.0, max(0.0, float(softness)))
    return SOFTNESS_HZ[0] + (SOFTNESS_HZ[1] - SOFTNESS_HZ[0]) * softness


def softness_of(scene, rig):
    """The character's Chest Softness (the panel's while it shows `rig`), SOFTNESS_DEFAULT when unknown."""
    from setup_wizard.kyoushvi import rig_settings
    value = rig_settings.get(rig, "ky_chest_softness", scene=scene)
    return SOFTNESS_DEFAULT if value is None else float(value)


def side_of(bone):
    """-1 for the left chest control (it answers early), +1 for the right one (late): from where it sits (+X is the
    character's left in Blender rigs), so PMX names in any order work."""
    return -1.0 if bone.bone.head_local.x >= 0.0 else 1.0


def detuned(points, side, per_frame=1.0):
    """`points` (Vectors, `per_frame` of them a frame) with the right side (side +1) DETUNE / 2 frames late (each
    point taken from that long before) and the left side (-1) as much early, so the two sides' peaks are DETUNE
    frames apart whatever else shapes them (the mesh's cap, the limit). Between points on a smooth curve through
    them (Catmull-Rom, as _between); past either end the end point is held."""
    shift = side * 0.5 * DETUNE * per_frame
    out, last = [], len(points) - 1
    for index in range(len(points)):
        at = min(max(index - shift, 0.0), float(last))
        i = int(math.floor(at))
        s = at - i
        if i >= last or s < 1e-12:
            out.append(points[min(i, last)].copy())
            continue
        p0, p1, p2, p3 = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, last)]
        out.append(0.5 * (2.0 * p1 + (p2 - p0) * s + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * s * s
                          + (3.0 * p1 - p0 - 3.0 * p2 + p3) * s * s * s))
    return out


def spring(anchors, dt, frequency=None):
    """The chest's mass on the damped spring behind `anchors` (rig-space points, one every `dt` seconds; the mass
    starts at rest on the first), ringing at `frequency` Hz (default _FREQUENCY). Returns the lag, mass - anchor, at
    every step."""
    omega = 2.0 * math.pi * (_FREQUENCY if frequency is None else frequency)
    stiffness, damping = omega * omega, 2.0 * _DAMPING_RATIO * omega
    mass, speed = anchors[0].copy(), Vector()
    previous, lags = anchors[0], []
    for anchor in anchors:
        anchor_speed = (anchor - previous) / dt
        speed += ((anchor - mass) * stiffness + (anchor_speed - speed) * damping) * dt
        mass += speed * dt
        lags.append(mass - anchor)
        previous = anchor
    return lags


def smooth(points, dt):
    """`points` (one every `dt` seconds) with jolts shorter than _SMOOTH taken out (a Gaussian, centred, so the
    motion is not delayed)."""
    import numpy as np
    sigma = _SMOOTH / dt
    radius = int(math.ceil(3.0 * sigma))
    if radius < 1 or len(points) < 3:
        return points
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    data = np.pad(np.array([tuple(p) for p in points]), ((radius, radius), (0, 0)), mode="edge")
    out = np.stack([np.convolve(data[:, axis], kernel, mode="valid") for axis in range(3)], axis=1)
    return [Vector(row) for row in out]


def _between(points, substeps):
    """`points` (one a frame) `substeps` times as often, on a smooth curve through them (Catmull-Rom), so the
    spring is not kicked on every frame."""
    out, last = [], len(points) - 1
    for i in range(last):
        p0, p1, p2, p3 = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, last)]
        for k in range(substeps):
            s = k / substeps
            out.append(0.5 * (2.0 * p1 + (p2 - p0) * s + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * s * s
                              + (3.0 * p1 - p0 - 3.0 * p2 + p3) * s * s * s))
    out.append(points[last].copy())
    return out


def limit_for(rig, strength):
    """How far (m) the chest may move at a Strength (see LIMIT)."""
    return body_size(rig) * (LIMIT[0] + LIMIT[1] * max(0.0, strength - 1.0))


# ---------------------------------------------------------------- Q-13: the mesh sets how far the chest may move
def _followers(rig, name):
    """Names of the bones that move with chest control `name`: itself, bones that copy it (Rigify ORG/DEF copies,
    WuWa's ORG-*_ChestBone01) and their children, and so on (PMX: the tip bone under the chest bone)."""
    found, grew = {name}, True
    while grew:
        grew = False
        for pose_bone in rig.pose.bones:
            if pose_bone.name in found:
                continue
            follows = pose_bone.parent is not None and pose_bone.parent.name in found
            follows = follows or any(c.type in _FOLLOW and getattr(c, "target", None) == rig
                                     and getattr(c, "subtarget", "") in found for c in pose_bone.constraints)
            if follows:
                found.add(pose_bone.name)
                grew = True
    return found


class _Side:
    """One chest control's weighted mesh edges, in the rig's rest space: what its keys do to them.

    A key (location `loc`, rotation `R`, both in the control's own space) moves a rest point p of the control's
    followers to h + B loc + B R B^T (p - h) (h, B: the control's rest head and orientation); a vertex moves by
    its share w of that (Blender's skinning: weights over the deforming bones' sum). Edge p0-p1 then becomes
    e + (w1 - w0) t + (B R B^T - I) (w1 (p1 - h) - w0 (p0 - h)), t = B loc."""

    def __init__(self, head, base3, edge, a, b, skin=None):
        import numpy as np
        self.head, self.base3, self.edge, self.a, self.b = head, base3, edge, a, b
        self.length = np.linalg.norm(edge, axis=1)
        self.directions = self.caps = None
        # for the posed check (enforce_posed): (rest points (V, 3), edge ends (E, 2), weights (V, B) over the
        # deforming bones' sum, bone names (B), the names of the bones that follow the control)
        self.skin = skin

    def stretch(self, locations, rotations, chunk=48, edges=None):
        """The largest share any edge stretches or shrinks by, for each key: locations (K, 3), rotations (K, 3, 3)
        in the control's space. `edges`: the edges each key acts on (K, E, 3; default: the rest edges).
        Returns (K,)."""
        import numpy as np
        base = self.base3
        moves = np.asarray(locations, float) @ base.T
        turns = base @ np.asarray(rotations, float) @ base.T - np.eye(3)   # (K, 3, 3), matmul (BLAS) not einsum
        out = np.empty(len(moves))
        for first in range(0, len(moves), chunk):
            t, r = moves[first:first + chunk], turns[first:first + chunk]
            own = self.edge[None] if edges is None else edges[first:first + chunk]
            length = np.linalg.norm(own, axis=2)
            moved = own + self.a[None, :, None] * t[:, None, :] + self.b @ r.transpose(0, 2, 1)
            out[first:first + chunk] = np.abs(np.linalg.norm(moved, axis=2) / np.maximum(length, 1e-12)
                                              - 1.0).max(axis=1)
        return out

    def stretch_of(self, shifts, edges=None):
        """stretch() for control-space shifts (K, 3), keyed as key_values keys them."""
        import numpy as np
        identity = Quaternion().to_matrix()
        locations, rotations = [], []
        for shift in shifts:
            location, rotation = key_values(identity, Vector(tuple(shift)))
            locations.append(tuple(location))
            rotations.append([tuple(row) for row in rotation.to_matrix()])
        return self.stretch(np.array(locations).reshape(-1, 3), np.array(rotations).reshape(-1, 3, 3),
                            edges=edges)

    def posed_edges(self, matrices, carry):
        """The edges (E, 3) as the body bends them at one frame without the chest's keys, turned into the control's
        rest orientation: matrices {bone: 4x4 rig-space skinning matrix (pose @ rest^-1)} of that frame, carry: the
        unkeyed control's (the followers move with it). The chest's key moves them as it moves the rest edges,
        turned by the carry, so stretch() on these gives the stretch the bent body really shows."""
        import numpy as np
        points, ends, weights, names, follow = self.skin
        stack = np.stack([carry if name in follow else matrices[name] for name in names])   # (B, 4, 4)
        moved = stack[:, :3, :3] @ points.T + stack[:, :3, 3:]                             # (B, 3, V)
        skinned = (weights.T[:, None, :] * moved).sum(axis=0).T                            # (V, 3)
        return (skinned[ends[:, 1]] - skinned[ends[:, 0]]) @ carry[:3, :3]

    def enforce_posed(self, shifts, frames, rate, steps=12):
        """Control-space shifts (K, 3) turned down where the posed edges (frames: one (matrices, carry) per shift,
        see posed_edges) still stretch past MAX_STRETCH: each such shift's largest safe share is found, then the
        shares are spread smoothly (a minimum over _ENVELOPE / 2 seconds each way, then a Gaussian as wide, so no
        frame ends above its own safe share and nothing snaps). Returns (K, 3)."""
        import numpy as np
        shifts = np.array(shifts, float).reshape(-1, 3)
        if self.skin is None or not len(shifts):
            return shifts
        over, edges = [], []
        for index, (matrices, carry) in enumerate(frames):
            posed = self.posed_edges(matrices, carry)
            if self.stretch_of(shifts[index:index + 1], posed[None])[0] > MAX_STRETCH:
                over.append(index)
                edges.append(posed)
        if not over:
            return shifts
        over, edges = np.array(over), np.stack(edges)
        low, high = np.zeros(len(over)), np.ones(len(over))
        for _ in range(steps):
            middle = 0.5 * (low + high)
            ok = self.stretch_of(shifts[over] * middle[:, None], edges) <= MAX_STRETCH
            low = np.where(ok, middle, low)
            high = np.where(ok, high, middle)
        share = np.ones(len(shifts))
        share[over] = low
        return shifts * np.minimum(_spread_share(share, rate), share)[:, None]

    def build_caps(self, top, steps=11):
        """For about _CAP_DIRECTIONS directions: the largest shift (up to `top`) whose key keeps every edge within
        MAX_STRETCH. The directions are spread evenly in the rig's axes and mirror-symmetric left to right (so the
        two sides of a symmetric character get mirror-equal caps), and kept in the control's own space."""
        import numpy as np
        golden = math.pi * (3.0 - math.sqrt(5.0))
        z = 1.0 - (np.arange(_CAP_DIRECTIONS) + 0.5) * 2.0 / _CAP_DIRECTIONS
        radius = np.sqrt(1.0 - z * z)
        angle = golden * np.arange(_CAP_DIRECTIONS)
        spread = np.stack([radius * np.cos(angle), radius * np.sin(angle), z], axis=1)
        half = spread[spread[:, 0] > 1e-9]
        rig_axes = np.concatenate([half, half * (-1.0, 1.0, 1.0), spread[np.abs(spread[:, 0]) <= 1e-9]])
        directions = rig_axes @ self.base3          # each row B^T r: the same direction in the control's space
        count = len(directions)
        low, high = np.zeros(count), np.full(count, float(top))
        fits = self.stretch_of(directions * top) <= MAX_STRETCH
        low[fits] = top
        open_ = ~fits
        for _ in range(steps):
            if not open_.any():
                break
            middle = 0.5 * (low + high)
            ok = self.stretch_of(directions[open_] * middle[open_, None]) <= MAX_STRETCH
            index = np.flatnonzero(open_)
            low[index[ok]] = middle[index[ok]]
            high[index[~ok]] = middle[index[~ok]]
        self.directions, self.caps = directions, low

    def cap_along(self, shifts):
        """The cap (largest shift that is safe) along each control-space shift's direction: the smallest of the
        _CAP_NEAREST worked-out directions nearest to it. Returns (K,)."""
        import numpy as np
        shifts = np.asarray(shifts, float).reshape(-1, 3)
        size = np.linalg.norm(shifts, axis=1)
        unit = np.where(size[:, None] > 1e-12, shifts / np.maximum(size, 1e-12)[:, None], (0.0, 0.0, 1.0))
        near = np.argpartition(-(unit @ self.directions.T), _CAP_NEAREST - 1, axis=1)[:, :_CAP_NEAREST]
        return self.caps[near].min(axis=1)

    def enforce(self, shifts, steps=14):
        """Control-space shifts (K, 3) with each one that still stretches an edge past MAX_STRETCH scaled down
        until it does not (the cap from cap_along is worked out on directions near it, so a few can be a hair
        over). Returns (K, 3)."""
        import numpy as np
        shifts = np.array(shifts, float).reshape(-1, 3)
        over = np.flatnonzero(self.stretch_of(shifts) > MAX_STRETCH)
        if not len(over):
            return shifts
        low, high = np.zeros(len(over)), np.ones(len(over))
        for _ in range(steps):
            middle = 0.5 * (low + high)
            ok = self.stretch_of(shifts[over] * middle[:, None]) <= MAX_STRETCH
            low = np.where(ok, middle, low)
            high = np.where(ok, high, middle)
        shifts[over] *= low[:, None]
        return shifts


def _mesh_key(rig, bones, meshes):
    def matrix(obj):
        return tuple(round(value, 6) for row in obj.matrix_world for value in row)
    return (rig.name, rig.data.name, matrix(rig), tuple(bone.name for bone in bones),
            tuple((obj.name, obj.data.name, len(obj.data.vertices), len(obj.data.edges), matrix(obj))
                  for obj in meshes))


def forget_meshes():
    """Drop the chest meshes read so far (they are read again on the next bake): after weights were edited."""
    _MESH_CACHE.clear()


_BOTH = "\x00both"      # _mesh_model key of the edges both chest controls move (_Both)


class _Both:
    """The edges weighted to both chest controls (between the breasts): both keys move them at once, so each side's
    own check (_Side) cannot see how far they stretch. terms: per control (a, b, base3) as in _Side; skin: (rest
    points, ends, weights, bone names, [followers of each control])."""

    def __init__(self, edge, terms, skin):
        self.edge, self.terms, self.skin = edge, terms, skin

    def stretch(self, shifts, scale, edges, carries=None):
        """The largest share any edge stretches or shrinks by, per frame: shifts [control-space (K, 3) per control],
        scale (K,) on all of them, edges (K, E, 3) without the chest, carries [(K, 4, 4) per control] (the unkeyed
        controls' carry, posed frames) or None (rest)."""
        import numpy as np
        identity = Quaternion().to_matrix()
        moved = np.array(edges, float)
        for side, (a, b, base) in enumerate(self.terms):
            locations, rotations = [], []
            for shift in np.asarray(shifts[side]) * np.asarray(scale)[:, None]:
                location, rotation = key_values(identity, Vector(tuple(shift)))
                locations.append(tuple(location))
                rotations.append([tuple(row) for row in rotation.to_matrix()])
            moves = np.array(locations).reshape(-1, 3) @ base.T
            turns = base @ np.array(rotations).reshape(-1, 3, 3) @ base.T - np.eye(3)
            delta = a[None, :, None] * moves[:, None, :] + b @ turns.transpose(0, 2, 1)
            if carries is not None:
                delta = delta @ carries[side][:, :3, :3].transpose(0, 2, 1)
            moved += delta
        length = np.linalg.norm(edges, axis=2)
        return np.abs(np.linalg.norm(moved, axis=2) / np.maximum(length, 1e-12) - 1.0).max(axis=1)

    def posed_edges(self, matrices, carries):
        """The edges (E, 3) as the body bends them at one frame without the chest's keys (rig space); carries: the
        unkeyed controls' carry (4x4 each), which their followers move with."""
        import numpy as np
        points, ends, weights, names, follows = self.skin
        stack = []
        for name in names:
            matrix = matrices[name]
            for follow, carry in zip(follows, carries):
                if name in follow:
                    matrix = carry
            stack.append(matrix)
        stack = np.stack(stack)
        skinned = (weights.T[:, None, :] * (stack[:, :3, :3] @ points.T + stack[:, :3, 3:])).sum(axis=0).T
        return skinned[ends[:, 1]] - skinned[ends[:, 0]]

    def enforce(self, shifts, frames, rate, steps=12):
        """Both controls' control-space shifts ([(K, 3), (K, 3)]) turned down together where these edges stretch
        past MAX_STRETCH (frames: one (matrices, carries) per shift for the body as posed, or None for the rest
        pose), spread smoothly as _Side.enforce_posed does. Returns the two (K, 3)."""
        import numpy as np
        shifts = [np.array(side, float).reshape(-1, 3) for side in shifts]
        count = len(shifts[0])
        if not count:
            return shifts
        if frames is None:
            edges = np.repeat(self.edge[None], count, axis=0)
            carries = None
        else:
            edges = np.stack([self.posed_edges(matrices, own) for matrices, own in frames])
            carries = [np.stack([np.asarray(own[side]) for _matrices, own in frames]) for side in range(2)]
        now = self.stretch(shifts, np.ones(count), edges, carries)
        over = np.flatnonzero(now > MAX_STRETCH)
        if not len(over):
            return shifts
        picked = [side[over] for side in shifts]
        held = None if carries is None else [side[over] for side in carries]
        low, high = np.zeros(len(over)), np.ones(len(over))
        for _ in range(steps):
            middle = 0.5 * (low + high)
            ok = self.stretch(picked, middle, edges[over], held) <= MAX_STRETCH
            low = np.where(ok, middle, low)
            high = np.where(ok, high, middle)
        share = np.ones(count)
        share[over] = low
        share = np.minimum(_spread_share(share, rate), share)
        return [side * share[:, None] for side in shifts]


def _spread_share(share, rate):
    """Safe shares spread smoothly: a minimum over _ENVELOPE / 2 seconds each way, then a Gaussian as wide (no frame
    ends above the minimum around it, so none above its own share)."""
    import numpy as np
    radius = max(1, int(round(0.5 * _ENVELOPE * rate)))
    lowest = np.lib.stride_tricks.sliding_window_view(np.pad(share, radius, mode="edge"), 2 * radius + 1).min(axis=1)
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / (radius / 3.0)) ** 2)
    return np.convolve(np.pad(lowest, radius, mode="edge"), kernel / kernel.sum(), mode="valid")


def _skin_rows(mesh, names, deform, points, ends):
    """(rest points (V, 3), ends (E, 2) into them, {bone: weights (V,)} over the deforming bones' sum) for the
    vertices of the edges `ends` (indices into the mesh)."""
    import numpy as np
    used = np.unique(ends)
    rows = {}
    total = np.zeros(len(used))
    for index, vertex in enumerate(used):
        for item in mesh.vertices[int(vertex)].groups:
            name = names.get(item.group)
            if name in deform and item.weight > 0.0:
                rows.setdefault(name, np.zeros(len(used)))[index] += item.weight
                total[index] += item.weight
    rows = {name: np.where(total > 1e-9, weights / np.maximum(total, 1e-9), 0.0) for name, weights in rows.items()}
    return points[used], np.searchsorted(used, ends), rows


def _joined_skin(pieces, follow):
    """One skin (see _Side) from the meshes' _skin_rows."""
    import numpy as np
    names = sorted({name for _points, _ends, rows in pieces for name in rows})
    points, ends, weights, offset = [], [], [], 0
    for piece_points, piece_ends, rows in pieces:
        points.append(piece_points)
        ends.append(piece_ends + offset)
        weights.append(np.stack([rows.get(name, np.zeros(len(piece_points))) for name in names], axis=1))
        offset += len(piece_points)
    return np.concatenate(points), np.concatenate(ends), np.concatenate(weights), names, set(follow)


def _mesh_model(scene, rig):
    """{chest control name: _Side} for the meshes the rig deforms, from their data and vertex weights (never an
    evaluated mesh: WuWa meshes evaluate empty in background runs), with the caps worked out; {} when no mesh is
    weighted to the chest (the cap is then left out). Read once per character (_MESH_CACHE)."""
    import numpy as np
    bones = chest_bones(rig)
    meshes = pm.character_meshes(scene, [rig]) if scene is not None else []
    key = _mesh_key(rig, bones, meshes)
    if key in _MESH_CACHE:
        return _MESH_CACHE[key]
    deform = {bone.name for bone in rig.data.bones if bone.use_deform}
    to_rig = rig.matrix_world.inverted()
    parts = {bone.name: [] for bone in bones}
    both = []
    follow = {bone.name: _followers(rig, bone.name) & deform for bone in bones}
    for obj in meshes:
        mesh = obj.data
        count = len(mesh.vertices)
        names = {group.index: group.name for group in obj.vertex_groups}
        wanted = {name: {index for index, group in names.items() if group in follow[name]} for name in follow}
        if not count or not any(wanted.values()):
            continue
        counted = {index for index, group in names.items() if group in deform}
        total = np.zeros(count)
        shares = {name: np.zeros(count) for name in follow}
        for vertex in mesh.vertices:
            for item in vertex.groups:
                if item.group in counted:
                    total[vertex.index] += item.weight
                    for name, groups in wanted.items():
                        if item.group in groups:
                            shares[name][vertex.index] += item.weight
        points = np.empty(count * 3)
        mesh.vertices.foreach_get("co", points)
        matrix = np.array(to_rig @ obj.matrix_world)
        points = points.reshape(count, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        ends = np.empty(len(mesh.edges) * 2, dtype=np.int64)
        mesh.edges.foreach_get("vertices", ends)
        ends = ends.reshape(-1, 2)
        for name, share in shares.items():
            weight = np.where(total > 1e-9, share / np.maximum(total, 1e-9), 0.0)
            w0, w1 = weight[ends[:, 0]], weight[ends[:, 1]]
            p0, p1 = points[ends[:, 0]], points[ends[:, 1]]
            keep = ((np.maximum(w0, w1) > 1e-3) & (np.minimum(w0, w1) < 0.999)
                    & (np.linalg.norm(p1 - p0, axis=1) >= _SHORT_EDGE))
            if keep.any():
                parts[name].append((p0[keep], p1[keep], w0[keep], w1[keep],
                                    _skin_rows(mesh, names, deform, points, ends[keep])))
        if len(shares) == 2:
            weights = [np.where(total > 1e-9, share / np.maximum(total, 1e-9), 0.0) for share in shares.values()]
            cross = np.linalg.norm(points[ends[:, 1]] - points[ends[:, 0]], axis=1) >= _SHORT_EDGE
            for weight in weights:
                cross &= np.maximum(weight[ends[:, 0]], weight[ends[:, 1]]) > 1e-3
            if cross.any():
                both.append((points[ends[cross, 0]], points[ends[cross, 1]],
                             [(weight[ends[cross, 0]], weight[ends[cross, 1]]) for weight in weights],
                             _skin_rows(mesh, names, deform, points, ends[cross])))
    model = {}
    top = 0.06 * body_size(rig)
    for bone in bones:
        if not parts[bone.name]:
            continue
        p0, p1, w0, w1 = (np.concatenate([piece[i] for piece in parts[bone.name]]) for i in range(4))
        head = np.array(bone.bone.head_local)
        side = _Side(head, np.array(bone.bone.matrix_local.to_3x3()), p1 - p0, w1 - w0,
                     w1[:, None] * (p1 - head) - w0[:, None] * (p0 - head),
                     _joined_skin([piece[4] for piece in parts[bone.name]], follow[bone.name]))
        side.build_caps(top)
        model[bone.name] = side
    if both:
        p0, p1 = np.concatenate([piece[0] for piece in both]), np.concatenate([piece[1] for piece in both])
        terms = []
        for index, bone in enumerate(bones):
            w0 = np.concatenate([piece[2][index][0] for piece in both])
            w1 = np.concatenate([piece[2][index][1] for piece in both])
            head = np.array(bone.bone.head_local)
            terms.append((w1 - w0, w1[:, None] * (p1 - head) - w0[:, None] * (p0 - head),
                          np.array(bone.bone.matrix_local.to_3x3())))
        skin = _joined_skin([piece[3] for piece in both], ())
        model[_BOTH] = _Both(p1 - p0, terms, skin[:4] + ([follow[bone.name] for bone in bones],))
    if len(_MESH_CACHE) > 8:
        _MESH_CACHE.clear()
    _MESH_CACHE[key] = model
    return model


def _local(base3s, shifts):
    """Rig-space shifts (K, 3) in the control's own space; base3s: one 3x3 orientation, or one per shift."""
    import numpy as np
    shifts = np.asarray(shifts, float).reshape(-1, 3)
    if isinstance(base3s, (list, tuple)):
        return np.array([tuple(base.inverted() @ Vector(tuple(row))) for base, row in zip(base3s, shifts)])
    return shifts @ np.array(base3s.inverted()).T


def _rig_space(base3s, locals_):
    import numpy as np
    if isinstance(base3s, (list, tuple)):
        return [base @ Vector(tuple(row)) for base, row in zip(base3s, locals_)]
    matrix = np.array(base3s)
    return [Vector(tuple(row)) for row in np.asarray(locals_) @ matrix.T]


def _posed_shifts(side, bone, shifts, base3s, bases, poses, keyed, rate):
    """`shifts` (rig space, one per sampled frame) with the keyed ones (indices `keyed`) turned down where the body's
    own bending at that frame (poses: the sampled frames' skinning matrices) would let an edge stretch past
    MAX_STRETCH (_Side.enforce_posed)."""
    import numpy as np
    unbind = bone.bone.matrix_local.inverted()
    frames = []
    for index in keyed:
        frames.append(({name: np.array(matrix) for name, matrix in poses[index].items()},
                       np.array(bases[index] @ unbind)))
    turns = [base3s[index] for index in keyed]
    local = side.enforce_posed(_local(turns, [tuple(shifts[index]) for index in keyed]), frames, rate)
    out = list(shifts)
    for index, shift in zip(keyed, _rig_space(turns, local)):
        out[index] = shift
    return out


def _both_shifts(both, bones, shifts_of, base3s_of, keyed, rate, frames=None):
    """The keyed shifts of both controls (shifts_of / base3s_of: rig-space shifts and orientations per control, one
    per sampled frame; indices `keyed`) turned down together where the edges both move stretch past MAX_STRETCH
    (_Both.enforce; frames: per keyed frame (skinning matrices, [carry per control]), or None for the rest pose).
    Changes shifts_of in place."""
    import numpy as np
    turns = [[base3s_of[bone.name][index] for index in keyed] for bone in bones]
    local = [_local(turns[side], [tuple(shifts_of[bone.name][index]) for index in keyed])
             for side, bone in enumerate(bones)]
    if frames is not None:
        frames = [({name: np.array(matrix) for name, matrix in matrices.items()}, [np.array(c) for c in carries])
                  for matrices, carries in frames]
    for side, (bone, scaled) in enumerate(zip(bones, both.enforce(local, frames, rate))):
        out = list(shifts_of[bone.name])
        for index, shift in zip(keyed, _rig_space(turns[side], scaled)):
            out[index] = shift
        shifts_of[bone.name] = out


def capped_shifts(side, lags, strength, limit, rate, base3s, sign=0.0, per_frame=1.0):
    """shown_shifts() with the mesh's cap: on top of `limit` the shift along each frame's direction stays within
    what keeps the chest's edges within MAX_STRETCH (`side`: a _Side, or None for no mesh), then detuned() for the
    side `sign` (-1 left, +1 right, 0 none; `per_frame` lags a frame), then every shift checked again with the
    exact key (_Side.enforce). base3s: the control's orientation (rig space), one for all lags or one per lag.
    Returns rig-space shifts."""
    import numpy as np
    if not lags:
        return []
    if side is None:
        shifts = shown_shifts(lags, strength, limit, rate)
        return _within(detuned(shifts, sign, per_frame), limit) if sign else shifts
    weighted = np.array([(lag.x * _GAIN[0], lag.y * _GAIN[1], lag.z * _GAIN[2]) for lag in lags])
    caps = side.cap_along(_local(base3s, weighted))
    shifts = shown_shifts(lags, strength, np.minimum(float(limit), np.maximum(caps, 1e-9)), rate)
    if sign:
        shifts = _within(detuned(shifts, sign, per_frame), limit)
    return _rig_space(base3s, side.enforce(_local(base3s, [tuple(s) for s in shifts])))


def _within(shifts, limit):
    """`shifts` no longer than `limit` (the curve detuned() reads between frames can bulge a hair past a peak)."""
    return [shift * min(1.0, limit / shift.length) if shift.length > limit else shift for shift in shifts]


def shown_shifts(lags, scale, limit, rate):
    """How far the chest is seen to move (rig space) for the spring's lags (`rate` a second): weighted per axis,
    times `scale` (Strength) and GAIN, then eased into `limit` metres by turning each stretch down evenly (the
    largest shift from _ENVELOPE seconds ahead, fading over _RELEASE seconds after it, sets it), so the bounce
    keeps its shape, gets smaller after a hit as a spring does, and never snaps. `limit`: one number, or one per lag
    (Q-13: the mesh's cap depends on the direction the chest moves in); the envelope then runs on each shift's
    share of its own limit."""
    import numpy as np
    if not lags:
        return []
    data = np.array([(lag.x * _GAIN[0], lag.y * _GAIN[1], lag.z * _GAIN[2]) for lag in lags]) * (scale * GAIN)
    if np.ndim(limit):
        limits = np.maximum(np.asarray(limit, float).reshape(-1), 1e-9)
        data = data / limits[:, None]
        limit = 1.0
    else:
        limits = None
    size = np.linalg.norm(data, axis=1)
    radius = max(1, int(round(_ENVELOPE * rate)))
    ahead = np.lib.stride_tricks.sliding_window_view(np.pad(size, (0, radius), mode="edge"), radius + 1).max(axis=1)
    keep = math.exp(-1.0 / (_RELEASE * rate))
    envelope, running = np.empty_like(ahead), 0.0
    for index, value in enumerate(ahead):
        running = max(running * keep, value)
        envelope[index] = running
    sigma = radius / 3.0
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    envelope = np.convolve(np.pad(envelope, radius, mode="edge"), kernel / kernel.sum(), mode="valid")
    knee = limit * _SHIFT_KNEE
    eased = np.where(envelope > knee, knee + (limit - knee) * np.tanh((envelope - knee) / max(limit - knee, 1e-9)),
                     envelope)
    gain = np.where(envelope > 1e-12, eased / np.maximum(envelope, 1e-12), 1.0)
    data *= gain[:, None]
    size = np.linalg.norm(data, axis=1)    # the smoothed envelope can sit a hair under a lone peak
    data *= np.minimum(1.0, limit / np.maximum(size, 1e-12))[:, None]
    if limits is not None:
        data *= limits[:, None]
    return [Vector(row) for row in data]


def key_values(base3, shift):
    """(location, rotation) in the control's own space for a rig-space `shift`; base3: the control's unposed
    orientation in rig space (3x3). The tilt turns the tip the way the chest moves across the bone."""
    location = base3.inverted() @ shift
    aim = (base3 @ Vector((0.0, 1.0, 0.0))).normalized()
    across = shift - aim * shift.dot(aim)
    angle = soft_limit(_TILT * across.length / _LEVER)
    axis = aim.cross(across)
    if angle < 1e-9 or axis.length < 1e-12:
        return location, Quaternion()
    rest = base3.normalized().to_quaternion()
    return location, rest.inverted() @ Quaternion(axis.normalized(), angle) @ rest


# ---------------------------------------------------------------- Beat Bounce: the spring on the bounce's dips
def beat_samples(rig, fps, beat, period, first, last, body, strength=1.0, influence=1.0, key=None):
    """Chest keys for Beat Bounce. The body dips at `beat` + k * `period` (frames); body(frame, points) gives how
    the bounce at Strength 1 moves rig-space points of the upper body at a (fractional) frame. The spring runs
    from _BEAT_SETTLE seconds before `first`, so it bounces alike after every dip; its lag is times `strength`
    (the bounce's Strength x Chest Strength), eased into the limit, then divided by the layer's `influence`
    (seen = key x influence). Keys on a grid with a whole number of keys per beat (about one a frame), so every
    beat's keys are the same. `key`: cache name for the spring's lags (Strength changes reuse them).
    Returns ({bone name: [(frame, location, rotation)]}, seen peak shift in cm); ({}, 0.0) when the rig has no
    chest bones or nothing would move."""
    bones = chest_bones(rig)
    if not bones or period <= 0.0 or strength <= 0.0:
        return {}, 0.0
    step = period / max(4, int(round(period)))
    times = [beat + n * step for n in range(math.ceil((first - beat) / step), math.floor((last - beat) / step) + 1)]
    if not times:
        return {}, 0.0
    scene = _scene_of(rig)
    frequency = frequency_for(softness_of(scene, rig))
    cache = (key, round(frequency, 6), DETUNE) if key is not None else None   # Softness changes the spring
    lags = _BEAT_CACHE.get(cache) if cache is not None else None
    if lags is None or len(next(iter(lags.values()))) != len(times):
        lead = math.ceil(_BEAT_SETTLE * fps / step)
        dt = step / _SUBSTEPS
        steps = [times[0] - lead * step + i * dt for i in range((lead + len(times) - 1) * _SUBSTEPS + 1)]
        rests = [_anchor(b.bone.matrix_local) for b in bones]
        moved = [body(t, rests) for t in steps]
        lags = {}
        for index, bone in enumerate(bones):
            run = spring(smooth([rests[index] + row[index] for row in moved], dt / fps), dt / fps, frequency)
            lags[bone.name] = run[lead * _SUBSTEPS::_SUBSTEPS]
        if cache is not None:
            if len(_BEAT_CACHE) > 8:
                _BEAT_CACHE.clear()
            _BEAT_CACHE[cache] = lags
    limit = limit_for(rig, strength)
    model = _mesh_model(scene, rig)
    divide = influence if influence > 1e-6 else 1.0
    samples, peak, shifts_of = {}, 0.0, {}
    for bone in bones:
        base3 = bone.bone.matrix_local.to_3x3()
        shifts_of[bone.name] = capped_shifts(model.get(bone.name), lags[bone.name], strength, limit, fps / step,
                                             base3, side_of(bone), 1.0 / step)
    if _BOTH in model and len(bones) == 2:
        _both_shifts(model[_BOTH], bones, shifts_of, {b.name: [b.bone.matrix_local.to_3x3()] * len(times)
                                                      for b in bones}, list(range(len(times))), fps / step)
    for bone in bones:
        base3 = bone.bone.matrix_local.to_3x3()
        rows = []
        for t, shift in zip(times, shifts_of[bone.name]):
            peak = max(peak, shift.length)
            location, rotation = key_values(base3, shift / divide)
            rows.append((t, location, rotation))
        samples[bone.name] = rows
    return samples, peak * 100.0


def _queue(writer, bone, rows, window):
    """Queue a control's rows [(frame, location, rotation)] on a keyops.Writer: the location, and the rotation in the
    control's own mode (see write_samples), each channel moving what lies in `window` out of the way (displace)."""
    if not rows:
        return 0
    frames = [frame for frame, _location, _rotation in rows]
    prop, values = _rotation_values(bone, [(frame, rotation) for frame, _location, rotation in rows])
    for name, items in (("location", [tuple(location) for _frame, location, _rotation in rows]),
                        (prop, [tuple(value) for _frame, value in values])):
        path = bone.path_from_id(name)
        for index in range(len(items[0])):
            writer.keys(path, index, frames, [item[index] for item in items], group=bone.name, displace=window)
    return len(rows)


def _chest_paths(bone):
    return [bone.path_from_id(prop) for prop in ("location", "rotation_quaternion", "rotation_euler")]


def _adopt(rig, bone):
    """Chest keys baked before the key ledger (the control's _TAG ranges and tails, or every chest key for a bake
    made before ranges were kept) become FEATURE's own, so Update and Clear take them out instead of keeping them
    as the user's. Keys FEATURE already owns are left as they are, and frames another feature owns stay that
    feature's, so running it again changes nothing (no flag is kept: Magic puts the action and the ledger back
    around its own chest bake). Returns the keys adopted."""
    if not (bone.get(_TAG) or bone.get(_TAIL_TAG)):
        return 0
    ranges = _baked_ranges(bone)
    windows = None if ranges is None else ranges + _tails(bone)
    paths = set(_chest_paths(bone))
    taken = {}
    for item in keyops.owned(rig):
        if item.data_path in paths and item.feature != FEATURE:
            taken.setdefault((item.data_path, item.index), []).append((item.first, item.last))
    adopted = 0
    for curve in action_fcurves(rig):
        if curve.data_path not in paths:
            continue
        spans = taken.get((curve.data_path, curve.array_index), [])
        frames = [point.co.x for point in curve.keyframe_points
                  if (windows is None or any(a - 1e-4 <= point.co.x <= b + 1e-4 for a, b in windows))
                  and not any(a - 1e-4 <= point.co.x <= b + 1e-4 for a, b in spans)]
        if frames:
            adopted += keyops.claim(rig, FEATURE, curve.data_path, curve.array_index, frames)
    return adopted


def write_samples(bone, rows):
    """Key rows [(frame, location, rotation)] on a control: the location, and the rotation in the control's own
    mode (the Endfield chest controls are Euler YXZ; a quaternion key on them would do nothing). Returns keys."""
    if not rows:
        return 0
    write_location_keys(bone, [(frame, location) for frame, location, _rotation in rows])
    prop, values = _rotation_values(bone, [(frame, rotation) for frame, _location, rotation in rows])
    if prop == "rotation_quaternion":
        write_rotation_keys(bone, values)
    else:
        write_euler_keys(bone, values)
    return len(rows)


def _rotation_values(bone, rows):
    """("rotation_quaternion" or "rotation_euler", rows with the rotation in the bone's own mode)."""
    if bone.rotation_mode == "QUATERNION":
        return "rotation_quaternion", rows
    eulers, previous = [], None
    for frame, rotation in rows:
        previous = (rotation.to_euler(bone.rotation_mode) if previous is None
                    else rotation.to_euler(bone.rotation_mode, previous))
        eulers.append((frame, previous))
    return "rotation_euler", eulers


def rewrite_samples(curves, bone, rows):
    """Put beat_samples rows into existing curves (of a layer's action that is not the rig's active one):
    {(data path, index): F-curve}. Same frames: only the values change; otherwise the keys are made again.
    Returns keys written (0 when the bone has no such curves, e.g. a bounce made before the chest shifted, or
    its rotation mode was changed since)."""
    if not rows:
        return 0
    prop, values = _rotation_values(bone, [(frame, rotation) for frame, _location, rotation in rows])
    channels = [(bone.path_from_id("location"), [(frame, location) for frame, location, _r in rows]),
                (bone.path_from_id(prop), values)]
    found = [[curves.get((path, index)) for index in range(len(entries[0][1]))] for path, entries in channels]
    if any(curve is None for group in found for curve in group):
        return 0
    for group, (_path, entries) in zip(found, channels):
        for index, curve in enumerate(group):
            points = curve.keyframe_points
            if len(points) != len(entries):
                while len(points):
                    points.remove(points[len(points) - 1], fast=True)
                points.add(len(entries))
            co = []
            for frame, value in entries:
                co += [frame, value[index]]
            points.foreach_set("co", co)
            curve.update()
    return len(rows)


def _bounce_moves_chest(rig):
    from setup_wizard.kyoushvi import bounce
    return bool(bounce.layer_chest(rig))


def _mute_bounce(rig):
    """Mute the Beat Bounce track for a moment. Returns it (to unmute), or None when there is nothing to mute."""
    from setup_wizard.kyoushvi import bounce
    track = rig.animation_data.nla_tracks.get(bounce.TRACK) if rig.animation_data else None
    if track is None or track.mute:
        return None
    track.mute = True
    return track


def _baked_ranges(bone):
    """Frame ranges this bone's chest keys were baked on: [[start, end], ...]; [] when never baked; None for a
    bake made before the ranges were remembered (all its chest keys count as baked)."""
    tag = bone.get(_TAG)
    if not tag:
        return []
    if isinstance(tag, str):
        try:
            return [[float(a), float(b)] for a, b in json.loads(tag)]
        except (ValueError, TypeError) as error:
            print("Animate: chest bake ranges on %s unreadable (%s); treating all its keys as baked" % (bone.name, error))
    return None


def _store_ranges(bone, ranges):
    if ranges:
        merged = []
        for a, b in sorted(ranges):
            if merged and a <= merged[-1][1] + 1.0:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        bone[_TAG] = json.dumps(merged)
    elif _TAG in bone:
        del bone[_TAG]


def _tails(bone):
    """[[end, last], ...]: the frames after a bake's range Make Chest also keyed (see _TAIL)."""
    try:
        return [[float(a), float(b)] for a, b in json.loads(bone.get(_TAIL_TAG) or "[]")]
    except (ValueError, TypeError) as error:
        print("Animate: chest tails on %s unreadable (%s); ignored" % (bone.name, error))
        return []


def _store_tails(bone, tails):
    if tails:
        bone[_TAIL_TAG] = json.dumps(tails)
    elif _TAIL_TAG in bone:
        del bone[_TAIL_TAG]


def _subtract(ranges, start, end):
    """`ranges` without [start, end] (whole frames)."""
    left = []
    for a, b in ranges:
        if b < start or a > end:
            left.append([a, b])
            continue
        if a < start:
            left.append([a, start - 1.0])
        if b > end:
            left.append([end + 1.0, b])
    return left


def _remove_keys(rig, bone, windows):
    """Remove the bone's location and rotation keys that fall in any of the (start, end) windows. Returns keys
    removed."""
    if not windows:
        return 0
    paths = {bone.path_from_id(p) for p in ("location", "rotation_quaternion", "rotation_euler")}
    removed = 0
    for curve in action_fcurves(rig):
        if curve.data_path not in paths:
            continue
        doomed = [p for p in curve.keyframe_points if any(a - 1e-4 <= p.co.x <= b + 1e-4 for a, b in windows)]
        for point in reversed(doomed):
            curve.keyframe_points.remove(point, fast=True)
        removed += len(doomed)
        curve.update()
    return removed


def _windows(bone, start=None, end=None):
    """(the frame windows clear(rig, start, end) takes the control's chest keys out of (None = all), the tails left
    after it), or None when the control has no chest bake."""
    ranges, tails = _baked_ranges(bone), _tails(bone)
    if ranges == [] and not tails:
        return None
    if start is None:
        return [None], []
    windows = [(start, end)] if ranges is None else [
        (max(a, start), min(b, end)) for a, b in ranges if a <= end and b >= start]
    # a tail goes with the range it follows: cleared when that range's end is cleared
    windows += [(a, b) for a, b in tails if start <= a <= end]
    return windows, [[a, b] for a, b in tails if not start <= a <= end]


def preview_back(rig, start=None, end=None):
    """How many keys clear(rig, start, end) gives back (the keys its bakes covered), worked out on copies by
    keyops.preview_clear: nothing changes. For the question a Clear asks first (S1-95)."""
    back = 0
    for bone in chest_bones(rig):
        found = _windows(bone, start, end)
        if found is None:
            continue
        paths = set(_chest_paths(bone))
        back += sum(keyops.preview_clear(rig, FEATURE, frame_range=window, paths=paths).restored
                    for window in found[0])
    return back


def clear(rig, start=None, end=None):
    """Remove the chest keys Chest Bounce baked (in [start, end], or all) and straighten the chest: through the key
    ledger, so the keys a bake covered (the user's chest keys on those frames) come back, and the user's own chest
    keys outside the baked ranges stay. Returns keys removed. Clearing all also takes the chest out of a Beat Bounce
    layer."""
    removed = 0
    if start is None and _bounce_moves_chest(rig):
        from setup_wizard.kyoushvi import bounce
        removed += bounce.remove_chest(rig)
    for bone in chest_bones(rig):
        ranges = _baked_ranges(bone)
        found = _windows(bone, start, end)
        if found is None:
            continue
        windows, left_tails = found
        _adopt(rig, bone)
        paths = set(_chest_paths(bone))
        for window in windows:
            removed += keyops.clear_owned(rig, FEATURE, frame_range=window, paths=paths).removed
        _store_tails(bone, left_tails)
        if start is None:
            _store_ranges(bone, [])
        elif ranges is not None:
            _store_ranges(bone, _subtract(ranges, start, end))
        bone.location = (0.0, 0.0, 0.0)
        bone.rotation_quaternion = Quaternion()
        bone.rotation_euler = (0.0, 0.0, 0.0)
    return removed


def _first_own_key_after(rig, bones, frame):
    """The first chest key after `frame` that Chest Bounce did not bake (the user's own), or None."""
    found = None
    for bone in bones:
        ranges = _baked_ranges(bone)
        if ranges is None:            # an older bake: every chest key counts as baked
            continue
        ranges = ranges + _tails(bone)
        paths = {bone.path_from_id(p) for p in ("location", "rotation_quaternion", "rotation_euler")}
        for curve in action_fcurves(rig):
            if curve.data_path not in paths:
                continue
            for point in curve.keyframe_points:
                x = point.co.x
                if x > frame + 0.5 and not any(a - 1e-4 <= x <= b + 1e-4 for a, b in ranges):
                    found = x if found is None else min(found, x)
    return found


def bake(scene, rig, start, end, strength=1.0, tail=False, *, softness=None):
    """Simulate the chest over [start, end] and key it, replacing any chest keys in that range. Follows the rig's
    own animation, the rig object's own movement included (a jump keyed on the object in Object Mode), but a
    Beat Bounce layer is left out (its chest, if any, is part of the bounce). `tail`: go on up to _TAIL seconds
    after `end` (never into the user's own chest keys), so a motion ending on the last frame still bounces and
    settles; the chest is at rest on the last key. `softness`: the Chest Softness (default: the character's own).
    Returns facts (peak: largest shift seen, cm; last: last keyed frame), or None when the rig has no chest
    bones. Runs bake_steps() to the end."""
    steps = bake_steps(scene, rig, start, end, strength, tail, softness=softness)
    try:
        while True:
            next(steps)
    except StopIteration as done:
        return done.value


def bake_steps(scene, rig, start, end, strength=1.0, tail=False, *, text="chest frame", softness=None):
    """bake() as a generator, one frame per yield (jobs.Progress), for a job (review fix: the chest re-bake after a
    motion blocked Blender for the whole span). The frames are stepped under bake.stepping, so only what the rig
    needs is evaluated (every other character's meshes are hidden too). Nothing changes before the last frame is
    read: closed at a yield (Esc), the rig is as it was. Returns what bake() returns."""
    from setup_wizard.kyoushvi import bake as frames
    from setup_wizard.kyoushvi.jobs import Progress
    bones = chest_bones(rig)
    if not bones or strength <= 0.0:
        return None
    start, end = int(start), int(end)
    fps = scene.render.fps / scene.render.fps_base
    last = end
    if tail:
        last = end + int(round(_TAIL * fps))
        own = _first_own_key_after(rig, bones, end)
        if own is not None:
            last = max(end, min(last, int(math.ceil(own)) - 1))
    offsets = {b.name: _rest_offset(b) for b in bones}
    sampled = list(range(int(start - round(_SETTLE * fps)), last + 1))
    bases = {b.name: [] for b in bones}
    worlds = []
    # The spring follows the rig's own animation only. A Beat Bounce layer is always left out: with its own
    # chest the bounce would count twice; without one (made with Chest Bounce off) the chest stays out of the
    # bounce, as chosen. Either way the keys here never double with the layer.
    model = _mesh_model(scene, rig)   # Q-13: the meshes' chest edges (read from data, before stepping hides them)
    skinned = sorted({name for side in model.values() if side.skin is not None for name in side.skin[3]})
    unbind = {name: rig.data.bones[name].matrix_local.inverted() for name in skinned}
    poses = []                        # per sampled frame {bone: skinning matrix}, for the posed stretch check
    muted = _mute_bounce(rig)
    current = scene.frame_current
    try:
        # The chest bones' own keys and pose do not move their parents: reading first, changing after is the same.
        with frames.stepping(scene, [rig]):
            for done, frame in enumerate(sampled):
                scene.frame_set(frame)
                worlds.append(rig.matrix_world.copy())
                for bone in bones:
                    bases[bone.name].append(bone.parent.matrix @ offsets[bone.name])  # where the body carries it
                if skinned:
                    poses.append({name: rig.pose.bones[name].matrix @ unbind[name] for name in skinned})
                yield Progress(done + 1, len(sampled), "%s %d" % (text, frame))
        samples, peak = {}, 0.0
        fade = max(1, int(round(_FADE * fps)))
        limit = limit_for(rig, strength)
        frequency = frequency_for(softness_of(scene, rig) if softness is None else softness)
        dt = 1.0 / (fps * _SUBSTEPS)
        keyed = [i for i, frame in enumerate(sampled) if frame >= start]
        shifts_of, base3s_of = {}, {}
        for bone in bones:
            # In the world, so moving the rig object moves the chest too; the lag is then turned back into the
            # rig's axes.
            anchors = [_anchor(world @ base) for world, base in zip(worlds, bases[bone.name])]
            lags = spring(smooth(_between(anchors, _SUBSTEPS), dt), dt, frequency)[::_SUBSTEPS]
            lags = [world.to_3x3().inverted() @ lag for world, lag in zip(worlds, lags)]
            base3s = [base.to_3x3() for base in bases[bone.name]]
            shifts = capped_shifts(model.get(bone.name), lags, strength, limit, fps, base3s, side_of(bone))
            if bone.name in model and model[bone.name].skin is not None:
                shifts = _posed_shifts(model[bone.name], bone, shifts, base3s, bases[bone.name], poses, keyed, fps)
            shifts_of[bone.name], base3s_of[bone.name] = shifts, base3s
        if _BOTH in model and len(bones) == 2:
            _both_shifts(model[_BOTH], bones, shifts_of, base3s_of, keyed, fps,
                         [(poses[i], [bases[bone.name][i] @ bone.bone.matrix_local.inverted() for bone in bones])
                          for i in keyed] if poses else None)
        for bone in bones:
            base3s, shifts, rows = base3s_of[bone.name], shifts_of[bone.name], []
            for frame, base3, shift in zip(sampled, base3s, shifts):
                if frame < start:
                    continue
                if frame > end and frame > last - fade:   # the tail's end: come to rest exactly
                    s = max(0.0, (last - frame) / float(min(fade, last - end)))
                    shift = shift * (s * s * (3.0 - 2.0 * s))
                peak = max(peak, shift.length)
                rows.append((frame,) + key_values(base3, shift))
            samples[bone.name] = rows
        for bone in bones:
            _adopt(rig, bone)                           # chest keys of a bake before the key ledger
            ranges = _baked_ranges(bone)
            # Keys go in the control's own rotation mode (Euler on Endfield): changing it would switch off the
            # bounce layer's chest keys and the user's own ones.
            if bone.rotation_mode == "AXIS_ANGLE":
                bone.rotation_mode = "QUATERNION"
            bone.location = (0.0, 0.0, 0.0)
            bone.rotation_quaternion = Quaternion()
            bone.rotation_euler = (0.0, 0.0, 0.0)
            if ranges is not None:                      # an older bake (ranges unknown) keeps counting as all
                _store_ranges(bone, ranges + [[float(start), float(end)]])
            # the tail is kept apart, so what the panel shows stays the range asked for
            tails = [[a, b] for a, b in _tails(bone) if b < start or a > last]
            _store_tails(bone, tails + ([[float(end), float(last)]] if last > end else []))
        # Still muted: a key inserted over a playing bounce layer would be corrected for the layer's chest.
        # Every frame of [start, last] gets the chest's key; the keys there before are moved out of the way and
        # come back on Clear (keyops displace).
        with keyops.Writer(rig, FEATURE) as writer:
            for bone in bones:
                _queue(writer, bone, samples[bone.name], (float(start), float(last)))
    finally:
        if muted is not None:
            muted.mute = False
    scene.frame_set(current)
    return {"bones": [b.name for b in bones], "frames": len(samples[bones[0].name]), "peak": peak * 100.0,
            "last": last}


def after(context, rig, start, end, male=False):
    """Hook for the generators: bake the chest when the toggle is on. Returns a short note for the report."""
    scene = context.scene
    if not scene.ky_chest_bounce or male or rig is None:
        return ""
    facts = bake(scene, rig, start, end, scene.ky_chest_bounce_strength)
    return ", chest bounce added" if facts else ""


def clear_range(rig, start, end):
    """Hook for the Clear buttons."""
    if any(b.get(_TAG) for b in chest_bones(rig)):
        clear(rig, start, end)


class KYOUSHVI_OT_BakeChest(Operator):
    bl_idname = "kyoushvi.bake_chest"
    bl_label = "Make Chest"
    bl_description = ("Make the chest bounce after the body's movement over the scene's frames, like a soft "
                      "spring: it lags, bounces back two or three times and settles. "
                      "Use it after you animate the body yourself (moving the whole character object counts too); "
                      "Walk and Idle do it for you when Chest Bounce is on. It goes on up to 1.5 seconds after the "
                      "last frame, so a jump that lands on the last frame still bounces: make the scene longer to "
                      "see it. It uses the Chest Bounce strength set in Motion. A Beat Bounce is left out (the bounce "
                      "bounces the chest itself when it is made with Chest Bounce on)")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and bool(chest_bones(rig))

    @registry.after_make(registry.CHEST)
    @character.transaction
    def execute(self, context):
        scene = context.scene
        facts = bake(scene, find_rig(context), scene.frame_start, scene.frame_end, scene.ky_chest_bounce_strength,
                     tail=True)
        if facts is None:
            self.report({"WARNING"}, "Chest Bounce strength is 0")
            return {"CANCELLED"}
        from setup_wizard.kyoushvi import bounce
        rig = find_rig(context)
        note = ""
        if _bounce_moves_chest(rig):
            note = "; the bounce keeps its own chest swing on the beat"
        elif bounce.bounce_strip(rig) is not None:
            note = "; the bounce was left out (make it again with Chest Bounce on to swing the chest on the beat)"
        if facts["peak"] < 0.05:
            self.report({"WARNING"}, "Chest made on frames %d-%d, but it hardly moves: the body does not move in "
                        "these frames (set the scene's frame range to your animation)" % (
                            scene.frame_start, scene.frame_end))
            return {"FINISHED"}
        if facts["last"] > scene.frame_end:
            note += "; it settles until frame %d, after the scene's end: make the scene longer to see it" % facts["last"]
        self.report({"INFO"}, "Chest made on frames %d-%d (moves up to %.1f cm%s)" % (
            scene.frame_start, scene.frame_end, facts["peak"], note))
        return {"FINISHED"}


class KYOUSHVI_OT_ClearChest(Operator):
    bl_idname = "kyoushvi.clear_chest"
    bl_label = "Clear Chest"
    bl_description = ("Remove the chest bounce: the chest keyframes it made (your own chest keys on other frames "
                      "stay), and the chest part of a bounce (the body keeps bouncing)")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and (any(b.get(_TAG) for b in chest_bones(rig)) or _bounce_moves_chest(rig))

    @registry.after_clear(registry.CHEST)
    @character.transaction
    def execute(self, context):
        removed = clear(find_rig(context))
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "%d chest keys removed" % removed)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_BakeChest, KYOUSHVI_OT_ClearChest)
_SCENE_PROPERTIES = {
    "ky_chest_bounce": bpy.props.BoolProperty(
        name="Chest Bounce", default=True,
        description="When a walk, dance or idle is made, the chest bounces after the body like a soft spring: "
                    "it lags, bounces back two or three times and settles (keyframes on the chest controls). With "
                    "a dance it bounces on every beat, as part of the dance (its Strength and X apply). Not used "
                    "for the Male walk"),
    "ky_chest_bounce_strength": bpy.props.FloatProperty(
        name="Chest Strength", default=1.0, min=0.0, max=3.0,
        description="How far the chest moves: 3 is about twice to three times 1. Not "
                    "live: it is used when you press Make or Update for the walk, dance or idle, or Make Chest. "
                    "After a change those buttons say Update"),
}


_SOFTNESS = bpy.props.FloatProperty(
    name="Chest Softness", default=SOFTNESS_DEFAULT, min=0.0, max=1.0,
    description="How soft the chest is: 0 bounces quickly and firmly (4 times a second), 1 slowly and softly "
                "(2 times a second); 0.5 is the bounce of before. Each character keeps its own. Not live: it is "
                "used when you press Make or Update for the walk, dance or idle, or Make Chest. After a change "
                "those buttons say Update")


def draw_softness(layout, context):
    """The Softness slider, next to Chest Strength (animate_sections.draw_chest_toggle)."""
    layout.prop(context.scene, "ky_chest_softness", text="Softness", slider=True)


def register():
    from setup_wizard.kyoushvi import rig_settings
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    rig_settings.scene_property("ky_chest_softness", _SOFTNESS, "chest")
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    from setup_wizard.kyoushvi import rig_settings
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    rig_settings.drop("ky_chest_softness")
    for name in list(_SCENE_PROPERTIES) + ["ky_chest_softness"]:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
