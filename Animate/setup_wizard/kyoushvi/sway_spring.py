# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Hair and cloth motion: a light driver-based sway, and spring bones baked to keyframes.

Sway costs almost nothing: one sine driver per bone, evaluated by Blender's fast expression
evaluator (no Python, no handler). Spring follows the body's motion and is baked, so
playback stays fast and renders match the viewport. Spec: docs/kyoushvi/specs/F2.3.md.

R1.7 (docs/kyoushvi/specs/R1.md): Hair / Clothes on-off toggles, and the spring bake keeps hair and
cloth out of the body. The body is a set of capsules around the deform bones (spine, neck, head,
arms, legs); each radius is measured from the character's own mesh. A strand that already lies
inside a capsule in the rest pose gets a smaller capsule, so nothing is pushed when the body is still.

The head is not a capsule: Rigify's head deform bone is only a few centimetres long, and strands rooted
in the head have to skip a capsule around it anyway. The face's own surface (the meshes with the face's
shape keys) is the head's collider instead (B-18): a strand keeps the gap it has from the face at rest,
at most 1.2 cm, so bangs no longer swing into the forehead and eyes.

A strand's mesh often reaches back over the scalp behind its first bone's pivot. That part swings the
other way, through the scalp, the face or a hood, so a bone swings no further than moves its mesh behind
the pivot by 1.2 cm (B-18).

S1-20 (docs/kyoushvi/specs/S1-20.md, audit PERF-01, PERF-11, PERF-V4, PERF-V5, SECONDARY-11): Make Spring is a job
(jobs.py) that steps the frames once for hair and clothes together, each with its own Feel, with every mesh hidden
while it steps (bake.stepping). The colliders are built once per bake from one pass over the meshes' vertex weights
(MeshScan), not once per part and per collider. It bakes the preview range while that is on (bake_range). Keys are
written only at the end, through keyops with the feature name "spring": Clear Spring takes out exactly those keys and
gives back the hair keys they covered, and Esc changes nothing. The keys are the same as the per-part bakes before
(the test compares them with the old bake kept as a reference).

S1-21 (docs/kyoushvi/specs/S1-21.md, audit SECONDARY-08 interim): Make Sway refuses on bones that carry a baked spring
(sway on top of a baked quaternion twists the hair) and offers to clear the spring first.

Q-10 (docs/kyoushvi/specs/Q-10.md, audit SECONDARY-01, -03, -06, -12, -V3): the physics is spring_solver (seconds, fixed
120 Hz steps, world space, inertia relative to the point a chain hangs from, gravity as a change from rest, 1 s
pre-roll, chain classes scaled by 1/sqrt(length), a per-chain Feel in FEEL_PROP). PRESETS are (Hz, damping ratio, m/s²).
Spring reads the whole pose per frame in one foreach_get and reads a frame at every solver step where the body jumps
within it (_inbetweens), so a CONSTANT key hits the hair the same at 24, 30 and 60 fps. Q-11 (specs/Q-11.md): the face
and torso shells are spherical depth maps (_depth_map), breasts are spheres that follow the chest bounce
(breast_spheres), skirts keep their neighbours' spacing (skirt_rings), and the 1-2-1 smoothing of B-24 is gone (the
solver's contacts no longer flicker).

Q-12 (specs/Q-12.md, audit SECONDARY-08): Make Spring and the automatic re-bakes (secondary.py) write the spring as an
NLA layer of its own (LAYER_TRACK, Combine) over the hair's own animation, which is what the bake follows; the user's
hair keys are never touched, Clear Spring is the layer going away (write_layer, clear_layer). Breeze (the sway) runs
in seconds and composes on top of a spring (spring ⊗ sway). bake_spring() still keys the rig's own action (Magic).
"""
import itertools
import json
import math
import re
import time
from collections import namedtuple
from contextlib import contextmanager

import bpy
import numpy as np
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_point_line

from setup_wizard.kyoushvi import (bake, character, character_profile, jobs, keyops, physics_bones, registry,
                                   spring_solver, timebase)
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.anim_utils import action_fcurves

COLLECTIONS = {"HAIR": ("Hair",), "CLOTHES": ("Clothes",), "BOTH": ("Hair", "Clothes")}
_NOT_SWINGING = character_profile.NOT_SWINGING_BONE
PRESETS = {  # Q-10: frequency (Hz) of a 25 cm chain, damping ratio, gravity (m/s²) as a change from rest
    # (real 25 cm hair swings at about 1.2 Hz: a rod pendulum, sqrt(3 g / 2 L) / 2 pi)
    "HAIR": (1.4, 0.45, 2.5),
    "CLOTH": (1.4, 0.55, 3.0),
    # W-04: Floaty damping 0.40 -> 0.55. At 1.1 Hz and 0.40 it rang with a walk's sway (0.9 Hz): the hair flared left
    # and right every step and flickered up to 19 degrees a frame on Kay; 0.55 keeps the slow, long follow-through
    "SOFT": (1.1, 0.55, 2.5),
    "STIFF": (3.5, 0.80, 0.5),
    # B-24: the hair's default. Kyoushvi found the hair "terlalu liar" on Soft (meant for skirts): Calm follows the
    # head and settles after one overshoot.
    "CALM": (2.2, 0.65, 1.5),
}
# U-04 / UX-13: the Feel presets are named by what they do, the same words for hair and cloth, short enough for one
# row at 280 px (U-02). The identifiers stay (saved files store them): HAIR = Lively (lightest damping, bounces back a
# few times), CLOTH = Heavy (the cloth default: heavier, settles quickly), SOFT = Floaty (slowest and loosest),
# STIFF = Stiff, CALM = Calm (the hair default).
PRESET_ITEMS = [("HAIR", "Lively", "Light and lively: swings out and bounces back a few times"),
                ("CLOTH", "Heavy", "Heavier, settles quickly"),
                ("SOFT", "Floaty", "Very loose and slow, a long follow-through"), ("STIFF", "Stiff", "Barely moves"),
                ("CALM", "Calm", "Follows the head closely and settles fast: hair that keeps its shape")]
FEATURE = "spring"      # the keyops feature name of the baked spring keys
PARTS = ("HAIR", "CLOTHES")


def preset_for(scene, part):
    """The Feel a part is baked with: the hair has its own (B-24), the clothes keep the original setting."""
    return scene.ky_spring_preset_hair if part == "HAIR" else scene.ky_spring_preset


def target_parts(target):
    return ("HAIR", "CLOTHES") if target == "BOTH" else (target,)


def bake_range(scene):
    """(first, last) frame a Hair & cloth bake covers: the preview range while it is on, else the scene's frame
    range (PERF-V5). Make Spring uses it, and so should the frame note under its button."""
    if scene.use_preview_range:
        return int(scene.frame_preview_start), int(scene.frame_preview_end)
    return int(scene.frame_start), int(scene.frame_end)


_SWAY_TAG = "ky_sway"
_SWAY_ANGLE = 0.035   # quaternion component at strength 1: about 4 degrees each way
_SWAY_PERIOD = 1.6    # seconds per swing at speed 1 (48 frames at 30 fps; before Q-12 it was 48 frames at any fps)
_SWAY_LAG = 0.7       # phase delay per bone down the chain, in radians
# A short bone on a fast limb cannot keep up and would flip over; no strand bends further than this.
MAX_SPRING_ANGLE = math.radians(50.0)
# W-04 (Kyoushvi, 2 Dec 2026, Kay walking): PMX hair and tails come as chains of many tiny bones (Kay: 30 bones of
# 1.3 cm per strand, a 25-bone tail). Simulated bone by bone they acted as a rope: a 50 degree wave ran down every
# strand. Consecutive bones of a chain are simulated together until they reach this length, and the result is spread
# over them along a smooth curve. Chains of longer bones (the WuWa and NTE characters: 5-10 cm) are not changed.
SEGMENT_MIN = 0.04   # metres (armature units)
_BODY_BONES = character_profile.BODY_COLLIDER_BONE
_SKIN_SHARE = 25.0      # percentile of the vertex distances around a bone taken as its radius (the skin side)
# B-29 (Kyoushvi, 21 Nov 2026, Elyms sitting: "cloth yang tidak sesuai"): around a leg a long coat or skirt can
# outnumber the skin, and the percentile above then lands on the cloth (Elyms' lower thigh: 29 cm, her skin 5 cm;
# Changli's shin 11 cm). A leg's radius is at most _INNER_SLACK times its innermost surface: the nearest vertex in each
# of _SECTORS angles x _SPANS stretches around the bone, their median. A bare leg (ratio 0.8-1.4 on the harness
# characters) keeps its radius. Only legs: inside a head or a torso the innermost surface is the mouth or a lining.
_LEG_BONES = re.compile(r"^DEF-(thigh|shin)", re.IGNORECASE)
_INNER_SLACK = 1.4
_SECTORS, _SPANS = 16, 4
_MARGIN = 0.006         # metres kept between a strand tip and the body
_REACH = 0.35           # colliders further than this (plus the strand length) from a bone never matter
# W-08 (Kyoushvi, 2-3 Dec 2026: "limit distance ... dibuat mendeteksi otomatis"): a hair or tail tip that rests near
# the body (within LIMIT_REACH of a body capsule) keeps at least LIMIT_SHARE of its rest distance from that bone, like
# a Limit Distance constraint ("Outside") whose distance is measured by itself. A capsule is a rough fit of the skin, so
# hair resting on the back or the shoulder went through the mesh before it reached the capsule (Kay: hair 132 -> 31
# points more than 1 cm inside the skin, tail 41 -> 8). Cloth is left out (see Spring.prepare_steps).
# W-09: its own switch, Limit Distance (Part.limit; before W-09 it went with Collide with Body). With Body off it is
# the only thing that keeps the strands from the body: the near pairs alone, the head's capsules among them.
LIMIT_SHARE = 0.95
LIMIT_REACH = 0.2       # metres beyond the capsule
_MUTED = "ky_motion_muted"   # on a pose bone: names of its follow-through constraints this module switched off


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def chains(rig, target, exclude=()):
    """Chains of bones (root first) from the rig's Hair / Clothes bone collections. `exclude`: bone names left out
    (a bone filed under both Hair and Clothes is baked once, with the part that comes first)."""
    names = set()
    for collection in rig.data.collections_all:
        if collection.name in COLLECTIONS[target]:
            names.update(bone.name for bone in collection.bones)
    # B-15: some setups file eye bones under Hair or Clothes ("+EyeBone L A01" on PMX models,
    # "ORG-EyeEffectCase" on WuWa). Swinging them would make the eyes wobble.
    names = {name for name in names if not _NOT_SWINGING.search(name) and name not in exclude}
    bones = rig.pose.bones
    found = []

    def walk(bone, chain):
        chain = chain + [bone]
        children = [child for child in bone.children if child.name in names]
        if not children:
            found.append(chain)
        for index, child in enumerate(children):
            # A fork continues the chain along its first child and starts new chains for the rest.
            walk(child, chain if index == 0 else [])

    for name in sorted(names):
        bone = bones[name]
        if bone.parent is None or bone.parent.name not in names:
            walk(bone, [])
    return [chain for chain in found if chain]


def _rotation_path(bone):
    return bone.path_from_id("rotation_quaternion")


def spring_paths(rig, part):
    """Data paths of the rotation curves a spring bake of `part` writes."""
    return {_rotation_path(bone) for chain in chains(rig, part) for bone in chain}


# ---------------------------------------------------------------- sway
def add_sway(rig, target, strength=1.0, speed=1.0, scene=None):
    """Give every target bone Breeze: a sine swing about its own X axis, `speed` swings per _SWAY_PERIOD seconds (the
    same at any fps). A bone without a spring gets it as a driver (live, almost free); a bone in the spring layer gets
    it inside the layer, on top of its spring (Q-12: spring ⊗ sway). Returns the number of bones."""
    scene = scene or bpy.context.scene
    physics_bones.file_unfiled(rig)
    remove_sway(rig, target)
    layered = layer_bones(rig)
    count = 0
    waves = {}
    found = chains(rig, target)
    around = _around_angles(found)
    for index, chain in enumerate(found):
        # R8 (Kyoushvi, 27 Nov 2026: "rok nya keangkat terlalu tinggi"): the swing grows down a chain, which was
        # made for 3-4 bone locks; on an 8-bone skirt chain the turns added up to about 70 degrees and lifted the
        # skirt. A chain swings at most as much in all as a 4-bone one (_SWAY_CHAIN).
        grow = [1.0 + 0.35 * depth for depth in range(len(chain))]
        fit = min(1.0, _SWAY_CHAIN / sum(grow))
        # a skirt's chains sway as one ring (phase by where the chain hangs around the hips), not each on its own:
        # neighbouring panels half a swing apart tore the skirt
        start = around.get(chain[0].name, 0.9 * (index % 5))
        for depth, bone in enumerate(chain):
            wave = [_SWAY_ANGLE * strength * grow[depth] * fit, 2.0 * math.pi * speed / _SWAY_PERIOD,
                    _SWAY_LAG * depth + start]
            bone[_SWAY_TAG] = True
            bone[_WAVE] = wave
            bone[_WAVE_BASE] = [_SWAY_ANGLE * grow[depth] * fit, 2.0 * math.pi / _SWAY_PERIOD]   # at 1 and 1
            if bone.name in layered:
                waves[bone.name] = wave
            else:
                bone.rotation_mode = "QUATERNION"
                _add_wave_driver(rig, bone, wave, scene)
            count += 1
    if waves:
        fps = timebase.fps(scene)
        _recompose(rig, [rig.pose.bones[name] for name in waves],
                   lambda bone, frames: _wave_rotations(waves[bone.name], frames, fps))
    return count


_SWAY_CHAIN = sum(1.0 + 0.35 * depth for depth in range(4))   # R8: the most a whole chain swings (a 4-bone lock)
_WAVE_BASE = "ky_sway_base"   # on a pose bone with Breeze: [X amplitude, radians per second] at Strength and Speed 1


def _around_angles(found):
    """{first bone of a chain: phase} for chains that hang around one bone as a skirt (three or more): the angle at
    which the chain hangs around them, so the sway runs round the skirt as one wave. Other chains: not in it."""
    from setup_wizard.kyoushvi import skirt_follow
    groups = {}
    for chain in found:
        parent = chain[0].parent
        key = parent.name if parent is not None else ""
        if key.startswith(skirt_follow.PREFIX):
            key = str(parent.bone.get(skirt_follow.OLD_PARENT, key))
        groups.setdefault(key, []).append(chain)
    out = {}
    for group in groups.values():
        if len(group) < 3:
            continue
        roots = np.array([tuple(chain[0].bone.head_local) for chain in group])
        centre = roots.mean(axis=0)
        for chain, root in zip(group, roots):
            out[chain[0].name] = float(math.atan2(root[1] - centre[1], root[0] - centre[0]))
    return out


def retune_sway(scene, rig=None):
    """Strength and Speed changed (R8: "tidak bisa kuatur"): the Breeze drivers follow them now, no Make Sway needed.
    Sway inside a spring layer is left to Make Sway / Make Spring (rewriting that layer per slider tick is too slow).
    Returns the number of drivers changed."""
    rig = rig if rig is not None else find_rig(bpy.context)
    if rig is None or getattr(rig, "pose", None) is None:
        return 0
    strength, speed = float(scene.ky_sway_strength), float(scene.ky_sway_speed)
    animation = rig.animation_data
    layered = layer_bones(rig)
    changed = 0
    for bone in rig.pose.bones:
        if not bone.get(_SWAY_TAG) or bone.name in layered or _WAVE_BASE not in bone or _WAVE not in bone:
            continue   # a sway made before R8 has no base: Make Sway again
        amplitude, omega = (float(v) for v in bone[_WAVE_BASE])
        wave = [amplitude * strength, omega * speed, float(bone[_WAVE][2])]
        curve = animation.drivers.find(bone.path_from_id("rotation_quaternion"), index=1) if animation else None
        if curve is None:
            continue
        curve.driver.expression = "%.5f*sin(frame*base/fps*%.5f-%.3f)" % tuple(wave)
        bone[_WAVE] = wave
        changed += 1
    return changed


def _sway_slider_changed(scene, _context=None):
    retune_sway(scene)


def remove_sway(rig, target, scene=None):
    """Remove the Breeze of the target bones: the driver, or its part of the spring layer. Bones without keys or a
    spring are straightened again. Returns the number of bones."""
    scene = scene or bpy.context.scene
    layered = layer_bones(rig)
    removed = 0
    inside = []
    for chain in chains(rig, target):
        for bone in chain:
            if not bone.get(_SWAY_TAG):
                continue
            wave = _wave_of(bone)
            if bone.name in layered and wave is not None:
                inside.append((bone, wave))
            else:
                _remove_wave_driver(rig, bone)
                if bone.name not in layered and not _keyed_channels(rig, bone, "rotation_quaternion")[0]:
                    bone.rotation_quaternion = Quaternion()
            del bone[_SWAY_TAG]
            if _WAVE in bone:
                del bone[_WAVE]
            if _WAVE_BASE in bone:
                del bone[_WAVE_BASE]
            removed += 1
    if inside:
        fps = timebase.fps(scene)
        waves = {bone.name: wave for bone, wave in inside}
        _recompose(rig, [bone for bone, _wave in inside],
                   lambda bone, frames: [w.inverted() for w in _wave_rotations(waves[bone.name], frames, fps)])
    return removed


# ---------------------------------------------------------------- the meshes, read once per bake (PERF-11)
class _ScannedMesh:
    """One character mesh: its rest positions and, per vertex group, the vertices in it with their weights."""

    def __init__(self, obj, read=True):
        self.obj = obj
        mesh = obj.data
        self.count = len(mesh.vertices)
        co = np.empty(self.count * 3)
        mesh.vertices.foreach_get("co", co)
        self.co = co.reshape(-1, 3)
        self.groups = {}   # group name -> (vertex indices rising, weights)
        self._faces = None
        if read:
            for _pause in self.read():
                pass

    def read(self, chunk=0):
        """Read the vertex weights: the one Python loop over them (everything else reads the arrays it fills). A
        generator that pauses after every `chunk` vertices (0: no pause), so a job can let Blender redraw."""
        names = {group.index: group.name for group in self.obj.vertex_groups}
        # flat lists in the loop, split by group with numpy afterwards (PERF-11, L-spring2: a dict lookup per entry
        # made this loop twice as slow as reading the entries; 145 000 of them on Changli)
        groups, weights, owners = [], [], []
        add_group, add_weight, add_owner = groups.append, weights.append, owners.append
        vertices = iter(self.obj.data.vertices)
        step = chunk if chunk > 0 else max(self.count, 1)
        index = 0
        while True:
            taken = 0
            for vertex in itertools.islice(vertices, step):
                for entry in vertex.groups:
                    add_group(entry.group)
                    add_weight(entry.weight)
                    add_owner(index)
                index += 1
                taken += 1
            if taken < step:
                break
            if chunk:
                yield   # after every `chunk` vertices, as before
        group = np.array(groups, dtype=np.int64)
        order = np.argsort(group, kind="stable")   # stable: each group's vertices stay rising
        group = group[order]
        weight = np.array(weights, dtype=np.float64)[order]
        owner = np.array(owners, dtype=np.int64)[order]
        starts = np.flatnonzero(np.diff(group)) + 1
        for first, last in zip(np.concatenate(([0], starts)), np.concatenate((starts, [len(group)]))):
            if first == last:
                continue
            name = names.get(int(group[first]))
            if name is not None:   # weights of a deleted group stay on the vertices: no group, no collider
                self.groups[name] = (owner[first:last], weight[first:last])

    def weights(self, name):
        """Each vertex's weight in group `name` (0 when it is not in it)."""
        out = np.zeros(self.count)
        found = self.groups.get(name)
        if found is not None:
            out[found[0]] = found[1]
        return out

    def faces(self):
        """(loop starts, corner counts, corner vertices, material indices), or None when the polygons are not stored
        in corner order (then the callers loop over the polygons themselves)."""
        if self._faces is None:
            mesh = self.obj.data
            count = len(mesh.polygons)
            start, total = np.empty(count, dtype=np.int32), np.empty(count, dtype=np.int32)
            material = np.zeros(count, dtype=np.int32)   # no material_index attribute: every face uses slot 0
            corners = np.empty(len(mesh.loops), dtype=np.int32)
            mesh.polygons.foreach_get("loop_start", start)
            mesh.polygons.foreach_get("loop_total", total)
            # the attributes are raw arrays: 30x faster than reading MeshPolygon.material_index face by face
            found = mesh.attributes.get("material_index")
            if found is not None and found.domain == "FACE" and len(found.data) == count:
                found.data.foreach_get("value", material)
            found = mesh.attributes.get(".corner_vert")
            if found is not None and len(found.data) == len(corners):
                found.data.foreach_get("value", corners)
            else:
                mesh.loops.foreach_get("vertex_index", corners)
            ordered = count > 0 and start[0] == 0 and bool((start[1:] == start[:-1] + total[:-1]).all()) \
                and int(start[-1] + total[-1]) == len(corners) and bool((total > 0).all())
            self._faces = (start, total, corners, material) if ordered else False
        return self._faces or None

    def polygons_where(self, vertex_ok, materials=None):
        """Indices (rising) of the polygons whose vertices are all vertex_ok, and whose material is in `materials`."""
        faces = self.faces()
        if faces is None:
            mesh = self.obj.data
            return np.array([polygon.index for polygon in mesh.polygons
                             if (materials is None or polygon.material_index in materials)
                             and all(vertex_ok[i] for i in polygon.vertices)], dtype=np.int64)
        start, _total, corners, material = faces
        ok = np.logical_and.reduceat(vertex_ok[corners], start)
        if materials is not None:
            ok &= np.isin(material, np.array(sorted(materials), dtype=np.int32))
        return np.flatnonzero(ok)

    def polygon_vertices(self, polygons):
        """[vertex indices of each polygon], in the order given."""
        faces = self.faces()
        if faces is None:
            mesh = self.obj.data
            return [mesh.polygons[int(index)].vertices[:] for index in polygons]
        start, total, corners, _material = faces
        return [tuple(corners[start[index]:start[index] + total[index]].tolist()) for index in polygons]

    def corner_mask(self, polygons):
        """Which vertices the given polygons use."""
        used = np.zeros(self.count, dtype=bool)
        faces = self.faces()
        if faces is None:
            for vertices in self.polygon_vertices(polygons):
                used[list(vertices)] = True
            return used
        start, total, corners, _material = faces
        chosen = np.zeros(len(start), dtype=bool)
        chosen[polygons] = True
        used[corners[np.repeat(chosen, total)]] = True
        return used


class MeshScan:
    """The character's meshes read once: head_shell, torso_shell, strand_vertices and body_colliders share it, so a
    bake of hair and clothes reads every vertex weight once instead of six times."""

    def __init__(self, scene, rig, read=True):
        self.meshes = [_ScannedMesh(obj, read=read) for obj in pm.character_meshes(scene, [rig])]

    def read(self, chunk=0):
        """For a scan made with read=False: read the weights, pausing every `chunk` vertices (a generator)."""
        for mesh in self.meshes:
            yield from mesh.read(chunk)


# ---------------------------------------------------------------- body colliders
def body_colliders(scene, rig, scan=None):
    """[(bone name, radius)] for the body's deform bones, radius measured from the character's meshes."""
    names = [bone.name for bone in rig.data.bones if _BODY_BONES.search(bone.name)]
    if not names:
        return []
    scan = scan if scan is not None else MeshScan(scene, rig)
    to_rig = rig.matrix_world.inverted()
    points = []
    for mesh in scan.meshes:
        matrix = np.array(to_rig @ mesh.obj.matrix_world)
        points.append(mesh.co @ matrix[:3, :3].T + matrix[:3, 3])
    if not points:
        return []
    points = np.concatenate(points)
    heads = np.array([rig.data.bones[n].head_local for n in names])
    tails = np.array([rig.data.bones[n].tail_local for n in names])
    distances = np.empty((len(points), len(names)))
    along = np.empty_like(distances)
    for index in range(len(names)):
        axis = tails[index] - heads[index]
        length = float(axis @ axis) or 1e-9
        t = np.clip((points - heads[index]) @ axis / length, 0.0, 1.0)
        distances[:, index] = np.linalg.norm(points - (heads[index] + t[:, None] * axis), axis=1)
        along[:, index] = t
    nearest = distances.argmin(axis=1)
    found = []
    for index, name in enumerate(names):
        mine = (nearest == index) & (along[:, index] > 0.1) & (along[:, index] < 0.9)
        if mine.sum() < 12:
            continue
        radius = float(np.percentile(distances[mine, index], _SKIN_SHARE))
        if _LEG_BONES.search(name):
            skin = _innermost(points[mine], heads[index], tails[index])
            if skin is not None:
                radius = min(radius, skin * _INNER_SLACK)
        found.append((name, radius))
    return found


def _innermost(points, head, tail):
    """The innermost surface around a bone: the nearest of `points` (rig space) in each angle sector and stretch along
    the bone's middle, their median (B-29). None when too few sectors have a point."""
    axis = tail - head
    length2 = float(axis @ axis)
    if length2 < 1e-12 or len(points) < 12:
        return None
    t = (points - head) @ axis / length2
    inner = (t > 0.1) & (t < 0.9)
    offsets = points[inner] - head - t[inner, None] * axis
    if len(offsets) < 12:
        return None
    unit = axis / math.sqrt(length2)
    across = np.cross(unit, (0.0, 0.0, 1.0) if abs(unit[2]) < 0.9 else (1.0, 0.0, 0.0))
    across /= np.linalg.norm(across)
    other = np.cross(unit, across)
    angle = np.arctan2(offsets @ other, offsets @ across)
    sector = ((angle + math.pi) / (2.0 * math.pi) * _SECTORS).astype(int) % _SECTORS
    span = np.clip(((t[inner] - 0.1) / 0.8 * _SPANS).astype(int), 0, _SPANS - 1)
    nearest = np.full(_SECTORS * _SPANS, np.inf)
    np.minimum.at(nearest, sector * _SPANS + span, np.linalg.norm(offsets, axis=1))
    nearest = nearest[np.isfinite(nearest)]
    return float(np.median(nearest)) if len(nearest) >= _SECTORS else None


def _segment_distance(point, head, tail):
    closest, t = intersect_point_line(point, head, tail)
    if t < 0.0:
        closest = head
    elif t > 1.0:
        closest = tail
    return (point - closest).length, closest


def _pairs(rig, found, colliders, limited=(), only_limited=False):
    """For each strand bone, the colliders it can touch and the radius it keeps from each. limited: the chains (lists
    of pose bones) that keep most of their rest gap (W-08 LIMIT_SHARE); the others keep the plain capsule.
    only_limited (W-09: Limit Distance on, Collide with Body off): only the limited chains, near the body, keep a
    gap."""
    bones = rig.data.bones
    pairs = {}
    limited = {chain[0].name for chain in limited if chain}
    for chain in found:
        limit = bool(chain) and chain[0].name in limited
        if only_limited and not limit:
            continue
        for bone in chain:
            head, tail = bone.bone.head_local, bone.bone.tail_local
            mine = []
            for name, radius in colliders:
                body = bones[name]
                if name == bone.name or _segment_distance(head, body.head_local, body.tail_local)[0] < radius:
                    continue   # the strand starts inside this part of the body (hair roots in the head)
                rest_tip = _segment_distance(tail, body.head_local, body.tail_local)[0]
                if rest_tip > radius + bone.bone.length + _REACH:
                    continue
                keep = min(radius + _MARGIN, rest_tip * 0.98)
                if limit and rest_tip <= radius + LIMIT_REACH:   # W-08: near the body: keeps most of its rest gap
                    keep = max(keep, LIMIT_SHARE * rest_tip)
                elif only_limited:
                    continue   # W-09: Limit Distance alone: no plain collision with the body
                mine.append((name, keep))
            pairs[bone.name] = mine
    return pairs


# ---------------------------------------------------------------- the head: the face's own surface
_HEAD_BONES = character_profile.HEAD_HOLDERS
_HEAD_NAME = character_profile.HEAD_BONE
_NOT_HEAD = character_profile.NOT_HEAD_BONE
_FACE_MATERIAL = re.compile(r"face|skin|eye|iris|顔|颜|脸|肌|目|瞳", re.IGNORECASE)   # the skin and the eyes (no hole)
_FACE_GAP = 0.012       # metres a strand bone keeps from the face at least (or its rest gap)
_MESH_GAP = 0.004       # metres a strand's mesh keeps from the face (or its rest gap)


class HeadShell:
    """The outermost surface of the face, in the head bone's space. A ray from the head's centre towards a
    point finds the face in that direction; a point nearer to the centre than the face is inside the head.
    Works with a face mesh that covers only the front of the head (no surface behind: no collision there)."""

    def __init__(self, bone_name, bvh, centre, reach):
        self.bone_name, self.bvh, self.centre, self.reach = bone_name, bvh, centre, reach

    def surface(self, point):
        """Distance from the centre to the outermost face surface towards the point, or None."""
        direction = point - self.centre
        if direction.length < 1e-9:
            return None
        direction.normalize()
        start, travelled, found = self.centre, 0.0, None
        for _hit in range(16):
            location, _normal, _index, distance = self.bvh.ray_cast(start, direction, self.reach - travelled)
            if location is None:
                break
            travelled += distance + 1e-5
            found = travelled
            start = location + direction * 1e-5
        return found

    def outermost(self, direction):
        """surface() along a unit direction with one ray cast: from `reach` back towards the centre, the first face it
        meets is the outermost one within reach (PERF-11, L-spring2: surface() walks out from the centre face by
        face, about three casts a direction; the depth map casts 37 000 directions on Changli)."""
        location, _normal, _index, distance = self.bvh.ray_cast(self.centre + direction * self.reach, -direction,
                                                                self.reach)
        return None if location is None else self.reach - distance

    def clearance(self, point):
        """How far the point is outside the face (negative: inside), or None with no face that way."""
        surface = self.surface(point)
        return None if surface is None else (point - self.centre).length - surface

    def push(self, point, keep):
        """The point moved out along its ray until it is `keep` outside the face."""
        surface = self.surface(point)
        offset = point - self.centre
        if surface is None or offset.length - surface >= keep:
            return point
        return self.centre + offset.normalized() * (surface + keep)


def _strand_weight(mesh, strands, other=()):
    """Each vertex's largest weight in a strand group (groups named in `other` do not count)."""
    out = np.zeros(mesh.count)
    for name in strands:
        found = mesh.groups.get(name)
        if found is not None and name not in other:
            np.maximum.at(out, found[0], found[1])
    return out


def _group_sum(mesh, names):
    """Each vertex's summed weight in the groups named (at most 1)."""
    out = np.zeros(mesh.count)
    for name in names:
        found = mesh.groups.get(name)
        if found is not None:
            np.add.at(out, found[0], found[1])
    return np.minimum(out, 1.0)


def head_shell(scene, rig, strands, scan=None, face_only=False):
    """The face's skin as a collider. Works for a separate face mesh (Endfield, NTE) and for one mesh for the
    whole character (WuWa, PMX): the skin is the polygons with a face/skin material (or, without one, the
    polygons of a shape-key mesh weighted fully to the head), never the strands' own polygons, and only near
    the head. None if the rig has no such face.

    face_only (W-08 round 2, PMX physics): the face and nothing over or around it. A PMX face hangs on the head's own
    helper bones (Yvonne, set up from her PMX: two of three of her face's polygons are weighted to head_up_jnt, the
    eyes, the brows and the jaw, not to the head bone), and every mesh of a PMX has shape keys: the default build took
    her hair cap, a headpiece and the skin of her neck and shoulders, and left a hole in front of her bangs. Here a face
    mesh has a face or skin material or is weighted to a bone under the head that is no strand, and only its polygons
    weighted to the head or such a bone count. `strands` should name every strand bone (they are no face bones)."""
    scan = scan if scan is not None else MeshScan(scene, rig)
    meshes = [mesh for mesh in scan.meshes if mesh.obj.data.polygons]
    candidates = {name for mesh in meshes for name in mesh.obj.vertex_groups.keys() if name in rig.data.bones
                  and (name in _HEAD_BONES or (_HEAD_NAME.search(name) and not _NOT_HEAD.search(name)))}
    if not candidates:
        return None
    weighed = []
    counts = dict.fromkeys(candidates, 0)
    for mesh in meshes:
        strand = _strand_weight(mesh, strands, candidates)   # a head bone counts as head, never as a strand
        heads = {name: mesh.weights(name) for name in candidates if name in mesh.obj.vertex_groups}
        for name, weights in heads.items():
            counts[name] += int((weights >= 0.5).sum())
        weighed.append((mesh, strand, heads))
    if face_only:
        # a candidate under another is a part of that head (a PMX face's head_up_jnt under the head bone): its
        # vertices count for the topmost one (a face weighted to one helper can outnumber the head bone's own)
        for name in list(counts):
            top, above = None, rig.data.bones[name].parent
            while above is not None:
                if above.name in candidates:
                    top = above.name
                above = above.parent
            if top is not None:
                counts[top] += counts.pop(name)
    head = max(counts, key=counts.get)   # the bone the head's skin is weighted to
    if counts[head] < 50:
        return None
    bone = rig.data.bones[head]
    face_bones = {child.name for child in bone.children_recursive if child.name not in strands} if face_only else ()
    to_head = bone.matrix_local.inverted() @ rig.matrix_world.inverted()
    pieces = []
    for mesh, strand, heads in weighed:
        data = mesh.obj.data
        weights = heads.get(head)
        skin = {index for index, material in enumerate(data.materials)
                if material is not None and _FACE_MATERIAL.search(material.name)}
        if face_only:
            under = _group_sum(mesh, face_bones)
            if not skin and not (under >= 0.5).any():
                continue   # hair or a hat over the head (its shape keys do not make it a face)
            weights = np.minimum(under + (weights if weights is not None else 0.0), 1.0)
        elif weights is None or (not skin and data.shape_keys is None):
            continue
        free = strand <= 0.3
        if face_only:
            kept = mesh.polygons_where(free & (weights >= 0.5), skin or None)
        elif skin:
            kept = mesh.polygons_where(free, skin)
        else:
            kept = mesh.polygons_where(free & (weights >= 0.5))
        if not len(kept):
            continue
        matrix = np.array(to_head @ mesh.obj.matrix_world)
        pieces.append((mesh, mesh.co @ matrix[:3, :3].T + matrix[:3, 3], weights, kept))
    on_head = []   # skin vertices weighted to the head bone: they set the head's centre and size
    for mesh, co, weights, kept in pieces:
        on_head.append(co[mesh.corner_mask(kept) & (weights >= 0.5)])
    on_head = np.concatenate(on_head) if on_head else np.empty((0, 3))
    if len(on_head) < 50:
        return None
    centre = (on_head.min(axis=0) + on_head.max(axis=0)) / 2.0
    reach = float(np.linalg.norm(on_head - centre, axis=1).max()) * 1.1
    vertices, polygons = [], []
    for mesh, co, _weights, kept in pieces:
        near = np.linalg.norm(co - centre, axis=1) <= reach   # body skin far from the head is left out
        close = kept[np.isin(kept, mesh.polygons_where(near))]
        offset = len(vertices)
        vertices.extend(co.tolist())
        polygons.extend([offset + index for index in polygon] for polygon in mesh.polygon_vertices(close))
    if not polygons:
        return None
    return HeadShell(head, BVHTree.FromPolygons(vertices, polygons), Vector(centre.tolist()), reach)


def _shell_needs(rig, found, shell, vertices):
    """For each strand bone near the face: the gap its tip and its middle keep from the face, and a few points of
    its own mesh (the side nearest the face) with the gap each keeps. A lock of hair is wider and thicker than
    its bone and turns with it, so its mesh, not only its bone, is kept off the face. No gap is larger than at
    rest, so a still head pushes nothing."""
    to_head = rig.data.bones[shell.bone_name].matrix_local.inverted()
    needs = {}
    for chain in found:
        for bone in chain:
            rest = bone.bone
            tail = to_head @ rest.tail_local
            if (tail - shell.centre).length > shell.reach + rest.length:
                continue
            head = to_head @ rest.head_local
            axis = tail - head
            span = axis.length_squared or 1e-12
            middle = (head + tail) / 2.0
            near = {True: [], False: []}   # mesh near the tip (outer half of the bone) / near the middle
            mesh = []
            for _weight, point in vertices.get(bone.name, ()):
                local = to_head @ point
                gap = shell.clearance(local)
                if gap is not None:
                    along = (local - head).dot(axis) / span
                    near[along >= 0.5].append(gap)
                    if along >= _SAMPLE_FROM:
                        mesh.append((gap, point))
            keep = []
            for point, outer in ((tail, True), (middle, False)):
                gap = shell.clearance(point)
                if gap is None:
                    keep.append(_FACE_GAP)
                elif near[outer]:
                    keep.append(min(gap, max(_FACE_GAP, gap - min(near[outer]) + _MESH_GAP)))
                else:
                    keep.append(min(gap, _FACE_GAP))
            needs[bone.name] = keep + [_mesh_samples(rest, mesh)]
    return needs


_SAMPLES = 8            # mesh points per strand bone checked against the face
_SAMPLE_SPACING = 0.006 # metres between them at least
# Only mesh along the outer part of a bone: pushing a point near the pivot out needs a big turn of the whole
# lock, which throws the hair through a hood or a hat (seen on Fluorite).
_SAMPLE_FROM = 0.4


def _mesh_samples(rest, mesh):
    """The bone's mesh points nearest the face, spread along it: (offset in the bone's rest space, gap kept)."""
    to_bone = rest.matrix_local.inverted()
    chosen = []
    for gap, point in sorted(mesh, key=lambda item: item[0]):
        if len(chosen) == _SAMPLES:
            break
        if gap > _FACE_GAP * 3.0:
            break   # the rest of this bone's mesh is far from the face
        if all((point - other).length >= _SAMPLE_SPACING for other, _offset, _keep in chosen):
            chosen.append((point, to_bone @ point, min(gap, _MESH_GAP)))
    return [(offset, keep) for _point, offset, keep in chosen]


# ---------------------------------------------------------------- the chest and back: the body's own surface
# B-24 (Kyoushvi, 19 Nov 2026: "ada rambut yang tembus ke dada"): the capsules around the spine are thinner than a
# chest, and a breast bone's capsule is only as wide as the bone (2 cm on Elyms), so long hair in front sank into
# the chest. As with the face (B-18), the torso's outermost surface (skin, or the clothes over it) is the collider.
_TORSO_BONES = character_profile.TORSO_BONE
_TORSO_HOLDERS = character_profile.TORSO_HOLDERS
_HEAD_CAPSULES = character_profile.HEAD_CAPSULE_BONE
_BODY_GAP = 0.008       # metres a strand bone keeps from the torso surface at least (or its rest gap)


def torso_shell(scene, rig, strands, scan=None):
    """The chest's and back's outermost surface in the chest bone's space (polygons weighted to the chest, breast
    and upper spine deform bones, not to a strand), or None when the rig has none."""
    holder = next((name for name in _TORSO_HOLDERS if name in rig.data.bones), None)
    torso_bones = {name for name in rig.data.bones.keys() if _TORSO_BONES.search(name)}
    if holder is None or not torso_bones:
        return None
    scan = scan if scan is not None else MeshScan(scene, rig)
    to_holder = rig.data.bones[holder].matrix_local.inverted() @ rig.matrix_world.inverted()
    vertices, polygons, used = [], [], []
    for mesh in scan.meshes:
        if not mesh.obj.data.polygons:
            continue
        torso = np.zeros(mesh.count, dtype=bool)
        for name in torso_bones:
            found = mesh.groups.get(name)
            if found is not None:
                torso[found[0][found[1] >= 0.5]] = True
        strand = _strand_weight(mesh, strands, torso_bones) > 0.3
        kept = torso & ~strand
        if not kept.any():
            continue
        matrix = np.array(to_holder @ mesh.obj.matrix_world)
        co = mesh.co @ matrix[:3, :3].T + matrix[:3, 3]
        offset = len(vertices)
        vertices.extend(co.tolist())
        polygons.extend([offset + index for index in polygon]
                        for polygon in mesh.polygon_vertices(mesh.polygons_where(kept)))
        used.append(co[kept])
    if not polygons:
        return None
    used = np.concatenate(used)
    centre = (used.min(axis=0) + used.max(axis=0)) / 2.0
    reach = float(np.linalg.norm(used - centre, axis=1).max()) * 1.05
    return HeadShell(holder, BVHTree.FromPolygons(vertices, polygons), Vector(centre.tolist()), reach)


def _torso_needs(rig, found, shell):
    """For each strand bone that can reach the torso: the gap its tip and middle keep from it (no more than at
    rest, so a still body pushes nothing)."""
    to_holder = rig.data.bones[shell.bone_name].matrix_local.inverted()
    needs = {}
    for chain in found:
        for bone in chain:
            rest = bone.bone
            tail = to_holder @ rest.tail_local
            if (tail - shell.centre).length > shell.reach + rest.length:
                continue
            keep = []
            for point in (tail, to_holder @ ((rest.head_local + rest.tail_local) / 2.0)):
                gap = shell.clearance(point)
                keep.append(_BODY_GAP if gap is None else min(gap, _BODY_GAP))
            needs[bone.name] = keep + [[]]
    return needs


# ---------------------------------------------------------------- mesh behind the pivot
_BEHIND_SWING = 0.012   # metres the mesh behind a bone's pivot may move when the bone swings


def strand_vertices(scene, rig, found, scan=None):
    """Bone name -> [(weight, rest position in rig space)] of the mesh each strand bone mostly moves
    (weight 0.5 or more: blending across a joint is normal skinning)."""
    bones = {bone.name for chain in found for bone in chain}
    owned = {name: [] for name in bones}
    scan = scan if scan is not None else MeshScan(scene, rig)
    for mesh in scan.meshes:
        names = [name for name in mesh.groups if name in bones]
        if not names:
            continue
        to_rig = rig.matrix_world.inverted() @ mesh.obj.matrix_world
        for name in names:
            indices, weights = mesh.groups[name]
            chosen = weights >= 0.5
            mine = owned[name]
            for index, weight in zip(indices[chosen].tolist(), weights[chosen].tolist()):
                mine.append((weight, to_rig @ Vector(mesh.co[index])))
    return owned


def swing_limits(scene, rig, found, vertices=None):
    """Bone name -> the largest swing (radians) that keeps the mesh behind its pivot within _BEHIND_SWING.
    Bones with no mesh behind the pivot (most of them) keep MAX_SPRING_ANGLE."""
    vertices = strand_vertices(scene, rig, found) if vertices is None else vertices
    limits = {}
    for chain in found:
        for bone in chain:
            rest = bone.bone
            axis = (rest.tail_local - rest.head_local).normalized()
            reach = 0.0
            for weight, point in vertices.get(bone.name, ()):
                offset = point - rest.head_local
                # clearly behind the pivot (over 120 degrees from the bone): swings the opposite way
                if offset.dot(axis) < -0.5 * offset.length:
                    reach = max(reach, weight * offset.length)
            limits[bone.name] = min(MAX_SPRING_ANGLE, _BEHIND_SWING / reach) if reach > 1e-6 else MAX_SPRING_ANGLE
    return limits


# ---------------------------------------------------------------- on / off
def _part_bones(rig, part):
    return [bone for chain in chains(rig, part) for bone in chain]


def set_moving(rig, part, moving):
    """Switch one part's motion (sway, baked spring, the setup's follow-through) on or off."""
    bones = _part_bones(rig, part)
    paths = {bone.path_from_id(prop) for bone in bones for prop in _ROTATION_PROPS}
    animation = rig.animation_data
    _action, _slot, bag = _layer_bag(rig)
    layer = list(bag.fcurves) if bag is not None else []
    for curve in list(animation.drivers if animation else []) + action_fcurves(rig) + layer:
        if curve.data_path in paths:
            curve.mute = not moving
    for bone in bones:
        if moving:
            for name in bone.get(_MUTED, []):
                constraint = bone.constraints.get(name)
                if constraint is not None:
                    constraint.enabled = True
            if _MUTED in bone:
                del bone[_MUTED]
        else:
            muted = [c.name for c in bone.constraints if c.type == "DAMPED_TRACK" and c.enabled]
            for name in muted:
                bone.constraints[name].enabled = False
            if muted:
                bone[_MUTED] = sorted(set(bone.get(_MUTED, [])) | set(muted))
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = Quaternion()
    return len(bones)


def apply_toggles(scene):
    for rig in pm.find_characters(scene):
        set_moving(rig, "HAIR", scene.ky_motion_hair_on)
        set_moving(rig, "CLOTHES", scene.ky_motion_clothes_on)


def _update_toggles(scene, _context=None):
    apply_toggles(scene)


def part_on(scene, part):
    """Whether the panel's Hair Moves / Clothes Move switch of `part` is on."""
    return bool(getattr(scene, "ky_motion_%s_on" % part.lower()))


def _switch_on(scene, target):
    """Making motion for a part that is switched off switches it on again."""
    for part in ("HAIR", "CLOTHES"):
        if target in (part, "BOTH") and not part_on(scene, part):
            setattr(scene, "ky_motion_%s_on" % part.lower(), True)


# ---------------------------------------------------------------- which keys are the spring's
def owned_span(rig, paths, feature=FEATURE):
    """(first, last) frame of the keys `feature` owns on the curves at `paths`, or None."""
    spans = [(record.first, record.last) for record in keyops.owned(rig, feature)
             if record.data_path in paths and record.count]
    if not spans:
        return None
    return int(math.floor(min(a for a, _b in spans) + 1e-6)), int(math.ceil(max(b for _a, b in spans) - 1e-6))


def adopt_legacy(rig, parts, feature=FEATURE):
    """Spring keys baked before S1-20 are not in the key ledger. Record the keys inside the frames the rig's spring
    record names as the spring's, so Update and Clear treat them as the spring's own (and not as the user's keys,
    which would come back after Clear). Curves the ledger already knows are left alone. Returns keys adopted."""
    if LAYER_RECORD in rig or layer_track(rig) is not None:
        return 0   # a spring layer (Q-12): the record's frames hold the user's own hair keys, never older spring keys
    recorded = _spring_records(rig)
    wanted = [(part, recorded[part]) for part in parts if "start" in (recorded.get(part) or {})]
    if not wanted:
        return 0
    known = {(record.data_path, record.index) for record in keyops.owned(rig, feature)}
    adopted = 0
    for part, entry in wanted:
        low, high = float(entry["start"]) - 1e-4, float(entry["end"]) + 1e-4
        for path in sorted(spring_paths(rig, part)):
            for index in range(4):
                if (path, index) in known:
                    continue
                curve = keyops.find_fcurve(rig, path, index)
                if curve is None or not len(curve.keyframe_points):
                    continue
                co = np.empty(len(curve.keyframe_points) * 2)
                curve.keyframe_points.foreach_get("co", co)
                frames = [frame for frame in co[0::2].tolist() if low <= frame <= high]
                if frames:
                    adopted += keyops.claim(rig, feature, path, index, frames)
    return adopted


def _spring_records(rig):
    from setup_wizard.kyoushvi import results
    return results.spring_parts(rig)


def sprung_parts(rig, target):
    """The parts of `target` whose bones carry baked spring keys (written by the spring, or recorded by an older
    Make Spring)."""
    from setup_wizard.kyoushvi import results
    if rig is None:
        return []
    recorded = results.spring_parts(rig)
    owned = {record.data_path for record in keyops.owned(rig, FEATURE) if record.count}
    keyed = {curve.data_path for curve in action_fcurves(rig) if len(curve.keyframe_points)}
    layered = layer_bones(rig)
    legacy = LAYER_RECORD not in rig
    found = []
    for part in target_parts(target):
        paths = spring_paths(rig, part)
        if paths & owned or (legacy and part in recorded and paths & keyed) or \
                any(bone.name in layered for chain in chains(rig, part) for bone in chain):
            found.append(part)
    return found


def clear_spring(rig, target, start=None, end=None, feature=FEATURE):
    """Take the target bones out of the spring layer (in a frame range, or all: clear_layer) and delete the spring
    keys an older Make Spring (or bake_spring with `feature`) keyed into the rig's own action, putting back the keys
    they covered; bones such a bake left without rotation keys are straightened. Returns the number of keys removed."""
    parts = target_parts(target)
    layered = layer_bones(rig) if feature == FEATURE else set()
    # with a layer the record's frames hold the user's own keys: only a rig without one has older keys to adopt
    legacy = LAYER_RECORD not in rig and layer_track(rig) is None
    removed = clear_layer(rig, parts, start, end) if feature == FEATURE else 0
    if legacy:
        adopt_legacy(rig, parts, feature)
    bones = [bone for part in parts for chain in chains(rig, part) for bone in chain]
    paths = {bone.path_from_id(prop) for bone in bones for prop in _ROTATION_PROPS}
    frame_range = None
    if start is not None or end is not None:
        frame_range = (-1e9 if start is None else float(start), 1e9 if end is None else float(end))
    in_action = keyops.clear_owned(rig, feature, frame_range=frame_range, paths=paths).removed if paths else 0
    if in_action:
        keyed = {curve.data_path for curve in action_fcurves(rig)
                 if curve.data_path in paths and len(curve.keyframe_points)}
        for bone in bones:   # an older spring's bones rest again, as its Clear left them
            if bone.name not in layered and not bone.get(_SWAY_TAG) and _rotation_path(bone) not in keyed:
                bone.rotation_quaternion = Quaternion()
    return removed + in_action


# ---------------------------------------------------------------- breasts: spheres that follow the chest bounce
_BREAST = re.compile(r"breast", re.IGNORECASE)
_BREAST_GAP = 0.006   # metres a strand bone keeps from a breast sphere at least (or its rest gap)


def breast_spheres(scene, rig, scan=None):
    """[(bone name, centre in the bone's rest frame, radius)] for the deform breast bones (SECONDARY-13): a sphere
    around the vertices weighted 0.5 or more to each, so hair lying on the bust follows the chest bounce."""
    names = [bone.name for bone in rig.data.bones if bone.name.startswith("DEF-") and _BREAST.search(bone.name)]
    if not names:
        return []
    scan = scan if scan is not None else MeshScan(scene, rig)
    to_rig = rig.matrix_world.inverted()
    found = []
    for name in names:
        points = []
        for mesh in scan.meshes:
            group = mesh.groups.get(name)
            if group is None:
                continue
            chosen = group[0][group[1] >= 0.5]
            if not len(chosen):
                continue
            matrix = np.array(to_rig @ mesh.obj.matrix_world)
            points.append(mesh.co[chosen] @ matrix[:3, :3].T + matrix[:3, 3])
        if not points:
            continue
        points = np.concatenate(points)
        if len(points) < 12:
            continue
        centre = (points.min(axis=0) + points.max(axis=0)) / 2.0
        radius = float(np.percentile(np.linalg.norm(points - centre, axis=1), 75.0))
        to_bone = np.array(rig.data.bones[name].matrix_local.inverted())
        local = to_bone[:3, :3] @ centre + to_bone[:3, 3]
        found.append((name, local, radius))
    return found


def _sphere_pairs(rig, found, spheres):
    """[(strand bone name, sphere index, radius kept)]: strand bones that can reach a breast sphere; a bone already
    closer at rest keeps that smaller gap (nothing is pushed when the body is still)."""
    pairs = []
    for chain in found:
        for bone in chain:
            rest = bone.bone
            for index, (name, local, radius) in enumerate(spheres):
                centre = rig.data.bones[name].matrix_local @ Vector(local.tolist())
                if (rest.head_local - centre).length < radius:
                    continue   # the strand starts inside it
                gap = min((rest.tail_local - centre).length, ((rest.head_local + rest.tail_local) / 2 - centre).length)
                if gap > radius + rest.length + _REACH:
                    continue
                pairs.append((bone.name, index, min(radius + _BREAST_GAP, gap * 0.98)))
    return pairs


# ---------------------------------------------------------------- the spring: one solver for every part (Q-10)
# W-09: what moves a part. PHYSICS: the Physics button (Animate's spring or PMX physics, by the Engine choice). DAMPED:
# the Damped Tracking button (damped_track.py, MikuMikuRig's damped tracking baked, no physics).
METHODS = ("PHYSICS", "DAMPED")
SOFTNESS = 0.4      # Tracking Softness: the influence of MMR's damped tracking on hair (Kyoushvi's friend), 30 fps


class Part:
    """One part of a spring bake: HAIR or CLOTHES, its Feel (frequency Hz, damping ratio, gravity m/s²), its frames,
    whether it keeps out of the body (collide), whether it keeps its distance (limit, W-09: Limit Distance; None = as
    collide, what a bake before W-09 did) and what moves it (method, softness: METHODS; on_physics, W-09 round 2:
    Damped Tracking on the Physics result, After Physics). Spring fills in the rest."""

    def __init__(self, name, params, start, end, collide=False, *, limit=None, method="PHYSICS", softness=SOFTNESS,
                 on_physics=False):
        if name not in PARTS:
            raise ValueError("A spring part is HAIR or CLOTHES, not %r" % (name,))
        if method not in METHODS:
            raise ValueError("A spring part is moved by %s, not %r" % (" or ".join(METHODS), method))
        self.name = name
        self.feel = spring_solver.Feel(*(float(value) for value in params))
        self.start, self.end = int(start), int(end)
        self.collide = bool(collide)
        self.limit = self.collide if limit is None else bool(limit)
        self.method = method
        self.softness = min(1.0, max(0.0, float(softness)))
        self.on_physics = bool(on_physics)
        self.chains = []      # [[PoseBone, ...]] root first
        self.bones = []
        self.shell = None
        self.torso = None
        self.classes = {}     # chain root name -> chain class (spring_solver.CLASSES)

    def __repr__(self):
        return "<Part %s %d-%d>" % (self.name, self.start, self.end)


_JUMP_MOVE = 0.015          # metres a chain root may move in a frame beyond _JUMP_GROWTH times its moves just before
_JUMP_TURN = math.radians(8.0)   # ... and the same for its turn, before the frame is checked for a jump
_JUMP_GROWTH = 2.0          # a jump moves a root far more than the frames before it; a fast smooth motion (a shin in a
#                             walk) moves it about as much from one frame to the next
_STRAIGHT = 0.002           # metres the middle of a frame may lie off the straight line between its ends ...
_STRAIGHT_SHARE = 0.15      # ... or this share of the frame's move (a CONSTANT key puts the middle at one end: 0.5)


def _turn_between(ra, rb):
    """(N,) rotations (radians) between matching (N,3,3) rotation matrices."""
    cosine = (np.einsum("nij,nij->n", ra, rb) - 1.0) / 2.0
    return np.arccos(np.clip(cosine, -1.0, 1.0))


def _turns(a, b):
    """(N,) rotations (radians) between matching (N,4,4) world matrices."""
    if not len(a):
        return np.zeros(0)
    return _turn_between(spring_solver.rotations(a)[0], spring_solver.rotations(b)[0])


class _Roots:
    """One frame's chain roots for the jump check (Spring._inbetweens): their origins and rotations, and how far each
    moved and turned since the frame before (None for the first), worked out once when the frame is read."""
    __slots__ = ("at", "rotation", "move", "turn")

    def __init__(self, roots, before=None):
        roots = np.asarray(roots)
        self.at = roots[:, :3, 3]
        self.rotation = spring_solver.rotations(roots)[0] if len(roots) else np.zeros((0, 3, 3))
        self.move = self.turn = None
        if before is not None:
            self.move = np.linalg.norm(self.at - before.at, axis=1)
            self.turn = _turn_between(before.rotation, self.rotation) if len(roots) else np.zeros(0)


def _largest_turn(a, b):
    """The largest rotation (radians) between matching (N,4,4) world matrices."""
    turns = _turns(a, b)
    return float(turns.max()) if len(turns) else 0.0


_SAME_POSE = 1e-6   # world units: poses whose every matrix entry and point differ less are the same (a held pose)


def _same_pose(a, b):
    """True when two spring_solver.Pose read at different frames are the same pose."""
    for x, y in zip(a, b):
        x, y = np.asarray(x), np.asarray(y)
        if x.shape != y.shape or (x.size and float(np.abs(x - y).max()) > _SAME_POSE):
            return False
    return True


def _cut(a, b, fps):
    """True when the body is cut between two spring_solver.Pose read a frame apart: a chain root or a strand bone
    moves faster than spring_solver.CARRY_SPEED (within a bake the solver carries the hair over such a frame)."""
    move = 0.0
    for x, y in ((a.roots, b.roots), (a.rigid, b.rigid)):
        x, y = np.asarray(x), np.asarray(y)
        if x.size and x.shape == y.shape:
            move = max(move, float(np.linalg.norm(x[:, :3, 3] - y[:, :3, 3], axis=1).max()))
    return move * float(fps) > spring_solver.CARRY_SPEED


FEEL_PROP = "ky_spring_feel"   # on a chain's first bone: a preset name that overrides its part's Feel (SECONDARY-V3)
CLASS_PROP = "ky_spring_class"  # on a chain's first bone: a chain class (spring_solver.CLASSES) instead of the guess
_DEPTH_ROWS, _DEPTH_COLS = 96, 192   # directions of a shell's depth map (PERF-V2)
_NEAREST_REACH = 0.05                # metres the nearest-surface fallback looks around a point


def chain_feel(chain, part_feel):
    """The Feel a chain is simulated with: its first bone's override (a preset name), else its part's."""
    name = chain[0].get(FEEL_PROP) if chain else None
    return spring_solver.Feel(*PRESETS[name]) if isinstance(name, str) and name in PRESETS else part_feel


def _head_reference(rig):
    """(centre, radius) of the head in armature space for classifying chains, or None."""
    for name in _HEAD_BONES:
        bone = rig.data.bones.get(name)
        if bone is not None and bone.length > 1e-4:
            centre = (bone.head_local + bone.tail_local) / 2.0
            return np.array(centre), max(bone.length / 2.0, 0.05)
    return None


def _depth_map(shell):
    """The shell's spherical depth map, built once and kept on it (ray casts from its centre, PERF-V2)."""
    found = getattr(shell, "depth", None)
    if found is None:
        centre = Vector(np.asarray(shell.centre).tolist()) if not isinstance(shell.centre, Vector) else shell.centre
        along = getattr(shell, "outermost", None)   # HeadShell: one cast a direction

        def outermost(direction):
            if along is not None:
                return along(Vector(direction.tolist()))
            return shell.surface(centre + Vector(direction.tolist()) * 1e-3)

        bvh = shell.bvh

        def nearest(points):
            closest = np.zeros((len(points), 3))
            normals = np.zeros((len(points), 3))
            ok = np.zeros(len(points), dtype=bool)
            for index, point in enumerate(points):
                location, normal, _face, _distance = bvh.find_nearest(Vector(point.tolist()), _NEAREST_REACH)
                if location is None:
                    continue
                # the face's own normal: outward on a mesh that renders right (between two breasts, pointing away
                # from the shell's centre would point into the other breast)
                closest[index], normals[index], ok[index] = tuple(location), tuple(normal.normalized()), True
            return closest, normals, ok

        found = shell.depth = spring_solver.DepthMap.from_rays(np.array(centre), shell.reach, outermost,
                                                               _DEPTH_ROWS, _DEPTH_COLS,
                                                               spring_solver.NearestCache(nearest))
    return found


_RING_OPENING = 2.5   # a gap between neighbouring chains this many times the usual one is an opening (a slit)


def skirt_rings(found, index_of):
    """[(bone index a, bone index b, rest distance)] tying the joints at the same depth of neighbouring clothes chains
    that hang from the same bone around it (a skirt, a coat's tails; Q-11, SECONDARY-07): three chains or more, in
    order around the vertical through their roots, not across an opening."""
    from setup_wizard.kyoushvi import skirt_follow
    groups = {}
    for chain in found:
        parent = chain[0].parent.name if chain[0].parent is not None else ""
        if parent.startswith(skirt_follow.PREFIX):
            # R8: Skirt Follows Legs hangs each chain from a helper of its own; the skirt is still one ring around
            # the bone it hung from before (without this the rings of a following skirt were gone)
            parent = str(chain[0].parent.bone.get(skirt_follow.OLD_PARENT, parent))
        groups.setdefault(parent, []).append(chain)
    rows = []
    for group in groups.values():
        if len(group) < 3:
            continue
        roots = np.array([tuple(chain[0].bone.head_local) for chain in group])
        centre = roots.mean(axis=0)
        angles = np.arctan2(roots[:, 1] - centre[1], roots[:, 0] - centre[0])
        order = np.argsort(angles)
        around = angles[order]
        gaps = np.diff(np.append(around, around[0] + 2.0 * math.pi))
        usual = float(np.median(gaps))
        for k in range(len(order)):
            if gaps[k] > _RING_OPENING * usual:
                continue
            first, second = group[order[k]], group[order[(k + 1) % len(order)]]
            for a, b in zip(first, second):
                if a.name in index_of and b.name in index_of:
                    rows.append((index_of[a.name], index_of[b.name], (a.bone.tail_local - b.bone.tail_local).length))
    return rows


# ---------------------------------------------------------------- other objects: a car, a chair, the floor (R8)
_STILL_MODIFIERS = {"ARMATURE", "CLOTH", "SOFT_BODY", "HOOK", "MESH_CACHE", "MESH_SEQUENCE_CACHE", "SURFACE_DEFORM",
                    "MESH_DEFORM", "LATTICE", "WAVE", "OCEAN", "DYNAMIC_PAINT", "FLUID", "EXPLODE", "PARTICLE_SYSTEM"}
OBSTACLE_MARGIN = 0.012   # metres a strand bone keeps from another object's surface (the cloth mesh around its bones)
_OBSTACLE_PAD = 0.3       # metres added around the strands when the objects near them are gathered
_OBSTACLE_HITS = 4        # surfaces a ray passes on its way out of objects before it gives up


def _animated(data):
    ad = getattr(data, "animation_data", None)
    return ad is not None and (ad.action is not None or len(ad.drivers) or len(ad.nla_tracks))


def _still(obj):
    """True when nothing moves or deforms the object during a shot (its transform, its parents', its shape)."""
    owner = obj
    while owner is not None:
        if _animated(owner) or len(owner.constraints) or owner.type == "ARMATURE" or owner.parent_type != "OBJECT" \
                or getattr(owner, "rigid_body", None) is not None:
            return False
        owner = owner.parent
    if any(m.type in _STILL_MODIFIERS for m in obj.modifiers):
        return False
    keys = getattr(obj.data, "shape_keys", None)
    return not (keys is not None and _animated(keys))


def obstacle_objects(scene, view_layer=None):
    """The scene's meshes hair and clothes stay out of (R8): visible, solid (not drawn as wire or bounds), still for
    the whole shot, and not part of any character (no Armature modifier, not under an armature)."""
    found = []
    for obj in scene.objects:
        if obj.type != "MESH" or obj.display_type in {"WIRE", "BOUNDS"}:
            continue
        layer = view_layer if view_layer is not None else bpy.context.view_layer
        if layer is not None and layer.objects.get(obj.name) is None:
            continue   # an object outside this view layer (visible_get would raise for it)
        if not obj.visible_get(view_layer=layer):
            continue
        owner, in_character = obj, False
        while owner is not None:
            if owner.type == "ARMATURE":
                in_character = True
                break
            owner = owner.parent
        if in_character or not _still(obj):
            continue
        found.append(obj)
    return found


class SceneObstacles:
    """Other objects of the scene as a collider (R8, Kyoushvi 27 Nov 2026: Laevatain sitting on a car's wing, her
    skirt and coat tails hung 22 cm deep inside the car). The still meshes near the strands are one world-space
    BVH, gathered again only when the strands move out of the region it covers (a walk): only the triangles inside
    that region are kept, so a 2.5 million triangle car costs the part behind the character.

    push() casts each strand bone from its head to its tip: a surface it enters (the ray meets the front of a face)
    stops it, the tip goes back over that face's plane, OBSTACLE_MARGIN out. Leaving an object is free, so a chain
    that hangs from inside one (a hip sunk into the seat) is not trapped in it; open shells work the same as closed
    meshes. Faces are taken as their normals say (outward); a mesh with flipped normals lets strands in."""

    def __init__(self, scene, rig, depsgraph=None):
        self.scene, self.rig = scene, rig
        self.depsgraph = depsgraph
        self.objects = obstacle_objects(scene)
        self._boxes = []
        for obj in self.objects:
            corners = np.array([tuple(obj.matrix_world @ Vector(c)) for c in obj.bound_box])
            self._boxes.append((corners.min(axis=0), corners.max(axis=0)))
        self.region = None          # (low, high) world box the tree covers
        self.tree = None
        self.box = None             # (low, high) of the kept triangles, padded by the margin
        self.used = set()           # names of the objects with triangles in the tree
        self.builds = 0
        self.triangles = 0
        self.seconds = 0.0

    def __bool__(self):
        return bool(self.objects)

    def cover(self, low, high):
        """Make the tree cover the box (low, high), world space: gathered again when it does not yet."""
        low, high = np.asarray(low, dtype=float), np.asarray(high, dtype=float)
        if self.region is not None and (low >= self.region[0]).all() and (high <= self.region[1]).all():
            return
        low, high = low - _OBSTACLE_PAD, high + _OBSTACLE_PAD
        if self.region is not None:
            low, high = np.minimum(low, self.region[0]), np.maximum(high, self.region[1])
        self.region = (low, high)
        self._build()

    def _build(self):
        started = time.perf_counter()
        low, high = self.region
        depsgraph = self.depsgraph or bpy.context.evaluated_depsgraph_get()
        verts, tris, base = [], [], 0
        self.used = set()
        for obj, (box_low, box_high) in zip(self.objects, self._boxes):
            if (box_high < low).any() or (box_low > high).any():
                continue
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                mesh.calc_loop_triangles()
                count = len(mesh.loop_triangles)
                if not count:
                    continue
                co = np.empty(len(mesh.vertices) * 3)
                mesh.vertices.foreach_get("co", co)
                corner = np.empty(count * 3, dtype=np.int64)
                mesh.loop_triangles.foreach_get("vertices", corner)
            finally:
                evaluated.to_mesh_clear()
            matrix = np.array(obj.matrix_world)
            co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            corner = corner.reshape(-1, 3)
            points = co[corner]                                   # (T,3,3)
            keep = ((points.max(axis=1) >= low).all(axis=1) & (points.min(axis=1) <= high).all(axis=1))
            if not keep.any():
                continue
            corner = corner[keep]
            used, remap = np.unique(corner, return_inverse=True)
            verts.append(co[used])
            tris.append(remap.reshape(-1, 3) + base)
            base += len(used)
            self.used.add(obj.name)
        if verts:
            verts, tris = np.concatenate(verts), np.concatenate(tris)
            self.tree = BVHTree.FromPolygons(verts.tolist(), tris.tolist(), all_triangles=True)
            self.box = (verts.min(axis=0) - OBSTACLE_MARGIN, verts.max(axis=0) + OBSTACLE_MARGIN)
            self.triangles = len(tris)
        else:
            self.tree, self.box, self.triangles = None, None, 0
        self.builds += 1
        self.seconds += time.perf_counter() - started

    def near(self, heads, tips, reach):
        """Rows of the bones whose head-to-tip segment comes within `reach` of the gathered surfaces' box."""
        if self.tree is None or not len(heads):
            return np.zeros(0, dtype=np.int64)
        low = np.minimum(heads, tips) - reach
        high = np.maximum(heads, tips) + reach
        inside = (high >= self.box[0]).all(axis=1) & (low <= self.box[1]).all(axis=1)
        return np.flatnonzero(inside)

    def push(self, heads, tips):
        """(hit (N,) bool, moves (N,3), normals (N,3)) for bones from heads to tips (world space): the move puts a tip
        that went into a surface back on its outer side; the normal is that face's (outward)."""
        count = len(heads)
        hit = np.zeros(count, dtype=bool)
        moves = np.zeros((count, 3))
        normals = np.zeros((count, 3))
        tree = self.tree
        if tree is None:
            return hit, moves, normals
        margin = OBSTACLE_MARGIN
        for row in range(count):
            head, tip = Vector(heads[row]), Vector(tips[row])
            along = tip - head
            length = along.length
            if length < 1e-9:
                continue
            along /= length
            origin, left = head, length + margin
            for _hit in range(_OBSTACLE_HITS):
                location, normal, _index, distance = tree.ray_cast(origin, along, left)
                if location is None:
                    break
                if normal.dot(along) < 0.0:   # the front of a face: going into an object
                    depth = (location - tip).dot(normal) + margin
                    if depth > 0.0:
                        target = self._resolve(head, tip, length, location, normal, distance + (length + margin - left))
                        hit[row] = True
                        moves[row] = tuple(target - tip)
                        normals[row] = tuple(normal)
                    break
                origin = location + along * 1e-4   # coming out of one: look further along
                left -= distance + 1e-4
                if left <= 0.0:
                    break
        return hit, moves, normals

    def _enters(self, head, tip):
        """True when the segment head -> tip goes into a surface (the front of a face)."""
        along = tip - head
        length = along.length
        if length < 1e-9:
            return False
        along /= length
        origin, left = head, length
        for _hit in range(_OBSTACLE_HITS):
            location, normal, _index, distance = self.tree.ray_cast(origin, along, left)
            if location is None:
                return False
            if normal.dot(along) < 0.0:
                return True
            origin = location + along * 1e-4
            left -= distance + 1e-4
            if left <= 0.0:
                return False
        return False

    def _resolve(self, head, tip, length, location, normal, reached):
        """Where the tip goes so the bone clears the surface it went into at `location`. First choice: turned about
        the head to pass just over the point it hit (a skirt hanging over the seat's edge drapes over it; lifting
        it onto the face's plane there let it fall off the edge again every step, and the skirt shimmered). When
        that still goes in (a bone high above a flat seat) or the hit is at the head: onto the face's plane."""
        margin = OBSTACLE_MARGIN
        onto = tip + normal * ((location - tip).dot(normal) + margin)
        found = []
        if reached > 2.0 * margin:
            aim = location + normal * margin - head
            if aim.length > 1e-9:
                found.append(head + aim.normalized() * length)
        found.append(onto)
        for point in found:
            if not self._enters(head, point):
                return point
        return found[0]


def _joined(parent, bone):
    """bone hangs straight on parent's tail (a chain may be simulated in one piece over that joint)."""
    if bone.parent is None or bone.parent.name != parent.name:
        return False
    gap = (bone.bone.head_local - parent.bone.tail_local).length
    return gap <= 0.1 * min(parent.bone.length, bone.bone.length)


def _rest_frame(first, chord):
    """A segment's rest frame (4x4, armature space): its first bone's, turned to point along the segment."""
    matrix = first.bone.matrix_local.copy()
    rotation = matrix.to_3x3().normalized()
    turn = rotation.col[1].rotation_difference(chord.normalized())
    out = (turn.to_matrix() @ rotation).to_4x4()
    out.translation = matrix.translation
    return out


def _hermite(u):
    """(h00, h10, h01, h11) cubic Hermite basis at u (arrays)."""
    u2, u3 = u * u, u * u * u
    return 2 * u3 - 3 * u2 + 1, u3 - 2 * u2 + u, -2 * u3 + 3 * u2, u3 - u2


class Segments:
    """W-04: which bones the solver moves together (SEGMENT_MIN), and back from its segments to every bone.

    groups: [fine bone indices] per segment, root first; of: (B,) segment of each bone. The solver sees one bone per
    segment, from the first bone's head to the last one's tail. Its result is laid along a curve through the
    segments' joints (cubic Hermite, tangents the mean of the neighbouring segments), each bone a chord of it."""

    def __init__(self, parts, bones):
        index_of = {bone.name: index for index, bone in enumerate(bones)}
        groups = []
        for part in parts:
            for chain in part.chains:
                start = len(groups)
                current, length, previous = [], 0.0, None
                for bone in chain:
                    if current and not _joined(previous, bone):
                        groups.append(current)
                        current, length = [], 0.0
                    current.append(index_of[bone.name])
                    length += bone.bone.length
                    previous = bone
                    if length >= SEGMENT_MIN:
                        groups.append(current)
                        current, length = [], 0.0
                if current:
                    last = groups[-1] if len(groups) > start else None
                    if (last is not None and length < SEGMENT_MIN
                            and _joined(bones[last[-1]], bones[current[0]])):
                        last.extend(current)   # a short end joins the segment before it
                    else:
                        groups.append(current)
        self.groups = groups
        self.count = len(bones)
        self.of = np.empty(self.count, dtype=np.int64)
        for index, group in enumerate(groups):
            self.of[group] = index
        self.first = np.array([group[0] for group in groups], dtype=np.int64)
        self.last = np.array([group[-1] for group in groups], dtype=np.int64)
        self.trivial = len(groups) == self.count

    def tip_segment(self, index):
        """The segment whose tip is this bone's tail, or None (a bone inside a segment)."""
        segment = int(self.of[index])
        return segment if self.last[segment] == index else None

    def layout(self, bones, parents, roots, feels, limits, windows, rings, keeps=None):
        """The solver's Layout over the segments (from the bones' own values: feels averaged, the smallest limit)."""
        down = Vector((0.0, 0.0, -1.0))
        seg_parents, seg_roots, lengths, seg_feels, seg_limits, gravity, seg_windows = [], [], [], [], [], [], []
        self.rest = []
        for group in self.groups:
            first, last = group[0], group[-1]
            parent = parents[first]
            seg_parents.append(int(self.of[parent]) if parent >= 0 else -1)
            seg_roots.append(roots[first])
            head, tail = bones[first].bone.head_local, bones[last].bone.tail_local
            lengths.append((tail - head).length)
            seg_feels.append(tuple(np.mean([feels[index] for index in group], axis=0)))
            seg_limits.append(min(limits[index] for index in group))
            seg_windows.append(windows[first])
            rest = _rest_frame(bones[first], tail - head)
            self.rest.append(rest)
            keep = 1.0 if keeps is None else keeps[first]
            gravity.append(tuple(keep * (rest.to_3x3().transposed() @ down)))
        seg_rings = []
        for a, b, distance in rings:
            sa, sb = self.tip_segment(int(a)), self.tip_segment(int(b))
            if sa is not None and sb is not None:
                seg_rings.append((sa, sb, distance))
        self._prepare_curve(bones, parents, lengths)
        return spring_solver.Layout(seg_parents, seg_roots, lengths, seg_feels, seg_limits, gravity, seg_windows,
                                    seg_rings)

    def _prepare_curve(self, bones, parents, seg_lengths):
        """Where each bone starts and ends along its segment's curve (share of the segment's rest length), and the
        segment each segment continues (its chain's next one, -1 at a chain's end)."""
        count = self.count
        u0, u1 = np.zeros(count), np.zeros(count)
        for group in self.groups:
            total = sum(bones[index].bone.length for index in group) or 1e-9
            along = 0.0
            for index in group:
                u0[index] = along / total
                along += bones[index].bone.length
                u1[index] = along / total
        self.h0, self.h1 = _hermite(u0), _hermite(u1)
        self.seg_parent = np.array([int(self.of[parents[g[0]]]) if parents[g[0]] >= 0 else -1 for g in self.groups],
                                   dtype=np.int64)
        following = np.full(len(self.groups), -1, dtype=np.int64)
        for segment, group in enumerate(self.groups):
            parent = parents[group[0]]
            if parent >= 0 and self.tip_segment(parent) is not None and _joined(bones[parent], bones[group[0]]):
                owner = int(self.of[parent])
                if following[owner] < 0:
                    following[owner] = segment
        self.following = following
        # the parent segment counts for a smooth start only where this segment hangs on its tip
        joined = np.array([self.seg_parent[s] >= 0 and following[self.seg_parent[s]] == s
                           for s in range(len(self.groups))], dtype=bool)
        self.joined_parent = joined
        self.bone_parents = np.asarray(parents, dtype=np.int64)
        depth = np.zeros(count, dtype=np.int64)
        for index, parent in enumerate(self.bone_parents.tolist()):
            depth[index] = depth[parent] + 1 if parent >= 0 else 0
        self.levels = [np.flatnonzero(depth == d) for d in range(int(depth.max()) + 1)] if count else []

    def rigid(self, fine, fine_lengths):
        """(S,4,4) world matrices of the segments from the bones' (B,4,4) as animated."""
        first, last = fine[self.first], fine[self.last]
        head = first[:, :3, 3]
        tail = last[:, :3, 3] + last[:, :3, 1] * fine_lengths[self.last][:, None]
        rotation = first[:, :3, :3]
        y_axis, _l = spring_solver._unit(rotation[:, :, 1])
        chord, _l = spring_solver._unit(tail - head)
        out = np.zeros((len(self.groups), 4, 4))
        out[:, :3, :3] = spring_solver.swing(y_axis, chord) @ rotation
        out[:, :3, 3] = head
        out[:, 3, 3] = 1.0
        return out

    def deltas(self, fine, heads, tips):
        """(B,4) each bone's spring delta (its own frame) for segments simulated to heads/tips (S,3), the bones
        animated as fine (B,4,4) world matrices."""
        chord = tips - heads
        size = np.linalg.norm(chord, axis=1)
        direction = chord / np.maximum(size, 1e-12)[:, None]
        start_dir = direction.copy()
        parent = self.seg_parent
        smooth = self.joined_parent
        if smooth.any():
            start_dir[smooth], _l = spring_solver._unit(direction[smooth] + direction[parent[smooth]])
        end_dir = direction.copy()
        going = self.following >= 0
        if going.any():
            end_dir[going], _l = spring_solver._unit(direction[going] + direction[self.following[going]])
        t0, t1 = start_dir * size[:, None], end_dir * size[:, None]
        seg = self.of
        p0, p1, m0, m1 = heads[seg], tips[seg], t0[seg], t1[seg]

        def at(h):
            return h[0][:, None] * p0 + h[1][:, None] * m0 + h[2][:, None] * p1 + h[3][:, None] * m1

        dirs, _l = spring_solver._unit(at(self.h1) - at(self.h0))
        rigid_r, _l = spring_solver.rotations(fine)[0], None
        target = np.empty((self.count, 3, 3))
        rot = np.empty((self.count, 3, 3))
        for level in self.levels:
            owners = self.bone_parents[level]
            inside = owners >= 0
            target[level] = rigid_r[level]
            if inside.any():
                bones, held = level[inside], owners[inside]
                target[bones] = rot[held] @ (rigid_r[held].transpose(0, 2, 1) @ rigid_r[bones])
            rot[level] = spring_solver.swing(target[level][:, :, 1], dirs[level]) @ target[level]
        local, _l = spring_solver._unit(spring_solver._rotate(target.transpose(0, 2, 1), dirs))
        return spring_solver.delta_quaternions(local)


SegmentPose = namedtuple("SegmentPose", spring_solver.Pose._fields + ("fine",))   # W-04: the bones' own too


class Spring:
    """The spring of several parts, simulated in one pass over the frames by spring_solver (Q-10).

    Every part's chains are one solver: a chain hanging from a bone of another part (a ribbon tied to a lock, a
    branch of a forked strand) follows that bone as simulated, in the same step.

        sim = Spring(scene, rig, [Part("HAIR", PRESETS["CALM"], 1, 900, True), ...])
        sim.prepare()                                    # colliders, built once for every part
        for frame in sim.frames: set the scene to it, sim.step(frame)
        sim.finish()                                     # sim.samples: bone name -> [(frame, Quaternion)]
    spring_steps() does this as the steps of a job.
    """

    def __init__(self, scene, rig, parts, skip=()):
        self.scene, self.rig = scene, rig
        self.parts = []
        taken = set(skip)   # skip: bones left out (bake_spring leaves the bones of the spring layer to it)
        for part in parts:
            part.chains = chains(rig, part.name, exclude=taken)
            part.bones = [bone for chain in part.chains for bone in chain]
            if part.chains and part.end >= part.start:
                self.parts.append(part)
                taken.update(bone.name for bone in part.bones)
        if self.parts:
            self.frames = list(range(min(p.start for p in self.parts), max(p.end for p in self.parts) + 1))
        else:
            self.frames = []
        self.waiting_frames = []   # before Q-10 a ribbon on the hair waited for a second pass; one solver needs none
        self.sample_arrays = {}     # bone name -> (frames (F,), quaternions (F,4)): finish(); `samples` as lists
        self._samples = None
        self.prepare_seconds = 0.0
        self.step_seconds = 0.0     # simulation only
        self.pass_seconds = {"main": 0.0, "waiting": 0.0}   # frame stepping and simulation, per pass
        self.stepped = 0
        self.ready = False
        self.solver = None
        self.clamped = 0            # bone-frames at their angle limit
        self.contacts = 0           # bone-frames touching a collider
        self._outputs = []          # (frame, deltas (B,4), the bones' own animated rotations (B,4))
        self.animated = {}          # bone name -> (frames, (F,4) quaternions): its own rotation as animated (finish())
        self.modes = {}             # bone name -> its rotation mode while baked
        self.rest = {}              # data path -> pose of the bones with no rotation keys (_sampling)
        self.changed_modes = {}     # bone name -> axis-angle mode it had: baked as a quaternion (_sampling)
        self.skipped = []           # bones write_layer could not layer (keyed in axis-angle)
        self._history = None        # _Roots of the last three frames (jump check)
        self._checked = None        # (Pose.roots, _Roots) _inbetweens worked out for the frame it checked
        self._preroll = None        # begin_steps: (the solver starts held on the first pose, jump history)
        self.preroll_seconds = 0.0
        self.obstacles = None       # R8: SceneObstacles (other objects), when Collide with Objects is on
        self._reach = 0.0           # world metres: the longest chain (how far a strand reaches from its bones)

    @property
    def bones(self):
        return [bone for part in self.parts for bone in part.bones]

    def prepare(self):
        """Build the colliders (once for every part) and the solver."""
        for _pause in self.prepare_steps():
            pass

    def prepare_steps(self, chunk=0):
        """prepare() as a generator that pauses between its parts (and every `chunk` vertices while reading the
        weights), so a job keeps each step short and Blender keeps drawing."""
        clock = time.perf_counter
        started = clock()
        scene, rig = self.scene, self.rig
        scan = MeshScan(scene, rig, read=False)
        for _pause in scan.read(chunk):
            self.prepare_seconds += clock() - started
            yield
            started = clock()
        collide = any(part.collide for part in self.parts)
        limit = any(part.limit for part in self.parts)   # W-09: Limit Distance measures from the body's capsules too
        colliders = body_colliders(scene, rig, scan) if collide or limit else []
        if getattr(scene, "ky_spring_collide_scene", False):
            obstacles = SceneObstacles(scene, rig)
            self.obstacles = obstacles if obstacles else None
        spheres = breast_spheres(scene, rig, scan) if collide else []
        bones = self.bones
        index_of = {bone.name: index for index, bone in enumerate(bones)}
        limits, pairs, sphere_pairs, shells = {}, {}, [], []
        for part in self.parts:
            self.prepare_seconds += clock() - started
            yield
            started = clock()
            found = part.chains
            strands = {bone.name for bone in part.bones}
            # called through the module (tests replace them to compare with and without a collider)
            part.shell = head_shell(scene, rig, strands, scan) if part.collide else None
            part.torso = torso_shell(scene, rig, strands, scan) if part.collide else None
            vertices = strand_vertices(scene, rig, found, scan)
            limits.update(swing_limits(scene, rig, found, vertices))
            if (part.collide or part.limit) and colliders:
                # Q-11: where a shell is the real surface (the face, the chest and back), the thinner capsules inside
                # it only fight it (a capsule's edge poking out pushes a lock's root and whips the lock)
                shells_cover = [pattern for shell, pattern in ((part.torso, _TORSO_BONES), (part.shell, _HEAD_CAPSULES))
                                if shell is not None]
                usable = [(name, radius) for name, radius in colliders
                          if not any(pattern.search(name) for pattern in shells_cover)]
                # W-08: the rest-gap limit on hair and tails only: cloth rests on the body, and a floor at its rest gap
                # pushed Kay's jacket out and made it shake (flicker 15 -> 48 degrees a frame)
                limited = [chain for chain in found if part.name == "HAIR" or
                           any(spring_solver.TAIL_NAMES.search(bone.name) for bone in chain)] if part.limit else []
                pairs.update(_pairs(rig, found, usable, limited, only_limited=not part.collide))
            if part.collide and spheres:
                sphere_pairs.extend(_sphere_pairs(rig, found, spheres))
            self.prepare_seconds += clock() - started
            yield
            started = clock()
            for shell, needs in ((part.shell, _shell_needs if part.shell is not None else None),
                                 (part.torso, _torso_needs if part.torso is not None else None)):
                if shell is None:
                    continue
                _depth_map(shell)
                found_needs = needs(rig, found, shell, vertices) if needs is _shell_needs else needs(rig, found, shell)
                shells.append((shell, found_needs))
        self._layout(bones, index_of, limits)
        self._colliders(bones, index_of, colliders, pairs, spheres, sphere_pairs, shells)
        self.solver = spring_solver.Solver(self.layout, scene, self.collider_set)
        self.ready = True
        self.prepare_seconds += clock() - started

    def _layout(self, bones, index_of, limits):
        rig = self.rig
        head = _head_reference(rig)
        parents, roots, lengths, feels, limit, gravity, windows, keeps = [], [], [], [], [], [], [], []
        root_names = []
        down = Vector((0.0, 0.0, -1.0))
        for part in self.parts:
            for chain in part.chains:
                rest_points = [bone.bone.head_local for bone in chain] + [chain[-1].bone.tail_local]
                kind = chain[0].get(CLASS_PROP)
                if not (isinstance(kind, str) and kind in spring_solver.CLASSES):
                    kind = spring_solver.classify(part.name, [tuple(p) for p in rest_points], head, chain[0].name)
                part.classes[chain[0].name] = kind
                numbers = spring_solver.bone_feels(chain_feel(chain, part.feel), kind,
                                                   [bone.bone.length for bone in chain])
                for bone, (frequency, damping, weight, follow) in zip(chain, numbers):
                    parent = bone.parent
                    if parent is not None and parent.name in index_of and index_of[parent.name] < index_of[bone.name]:
                        parents.append(index_of[parent.name])
                        roots.append(-1)
                    else:
                        parents.append(-1)
                        key = parent.name if parent is not None else ""
                        if key not in root_names:
                            root_names.append(key)
                        roots.append(root_names.index(key))
                    lengths.append(bone.bone.length)
                    feels.append((frequency, damping, weight, follow))
                    limit.append(limits.get(bone.name, MAX_SPRING_ANGLE))
                    rest = bone.bone.matrix_local.to_3x3().normalized()
                    keep = 1.0 - spring_solver.HANG.get(kind, 0.0)   # W-04: a tail hangs from its rest shape
                    keeps.append(keep)
                    gravity.append(tuple(keep * (rest.transposed() @ down)))
                    windows.append((part.start, part.end))
                    self.modes[bone.name] = bone.rotation_mode
        rings = [row for part in self.parts if part.name == "CLOTHES" for row in skirt_rings(part.chains, index_of)]
        longest = max((sum(bone.bone.length for bone in chain) for part in self.parts for chain in part.chains),
                      default=0.0)
        self._reach = longest * max(rig.matrix_world.to_scale())
        self._windows = np.asarray(windows, dtype=float).reshape(-1, 2)   # per bone (finish)
        self._lengths = np.asarray(lengths, dtype=float)
        segments = Segments(self.parts, bones)
        if segments.trivial:
            self.segments = None
            self.layout = spring_solver.Layout(parents, roots, lengths, feels, limit, gravity, windows, rings)
        else:
            self.segments = segments
            self.layout = segments.layout(bones, parents, roots, feels, limit, windows, rings, keeps)
        self._root_names = root_names
        pose = rig.pose.bones
        names = list(pose.keys())
        position = {name: index for index, name in enumerate(names)}
        self._pose_count = len(names)
        self._bone_rows = np.array([position[bone.name] for bone in bones], dtype=np.int64)
        self._parent_rows = np.array([position[bone.parent.name] if bone.parent is not None else -1
                                      for bone in bones], dtype=np.int64)
        self._root_rows = np.array([position[name] if name else -1 for name in root_names], dtype=np.int64)
        self._position = position
        # the bones' own rotations are read per frame in their own modes (Q-12: the spring sits on top of them)
        groups = {}
        for row, bone in enumerate(bones):
            mode = bone.rotation_mode
            prop = rotation_prop(bone)
            groups.setdefault(prop, {}).setdefault(mode, ([], []))
            groups[prop][mode][0].append(row)
            groups[prop][mode][1].append(position[bone.name])
        reads = []
        for prop, modes in groups.items():
            size = 4 if prop != "rotation_euler" else 3
            convert = {"rotation_quaternion": lambda values, _order: values / np.maximum(
                np.linalg.norm(values, axis=1, keepdims=True), 1e-12),
                "rotation_axis_angle": lambda values, _order: spring_solver.quat_from_axis_angle(values),
                "rotation_euler": spring_solver.quat_from_euler}[prop]
            reads.append((prop, size, [(np.array(a, dtype=np.int64), np.array(b, dtype=np.int64), mode)
                                       for mode, (a, b) in modes.items()], convert))
        self._rotation_reads = reads

    def _colliders(self, bones, index_of, colliders, pairs, spheres, sphere_pairs, shells):
        rig = self.rig
        position = self._position
        segments = self.segments
        if segments is not None:
            # W-04: a segment collides at its tip and middle as its last bone did (the bones inside it are not tested)
            index_of = {name: segments.tip_segment(index) for name, index in index_of.items()}
            pairs = {name: found for name, found in pairs.items() if index_of.get(name) is not None}
            sphere_pairs = [(bone, index, radius) for bone, index, radius in sphere_pairs
                            if index_of.get(bone) is not None]
        capsule_names = sorted({name for found in pairs.values() for name, _radius in found})
        capsule_index = {name: index for index, name in enumerate(capsule_names)}
        self._capsule_rows = np.array([position[name] for name in capsule_names], dtype=np.int64)
        self._capsule_lengths = np.array([rig.data.bones[name].length for name in capsule_names])
        capsule_pairs = [(index_of[bone], capsule_index[name], radius)
                         for bone, found in pairs.items() for name, radius in found]
        self._sphere_rows = np.array([position[name] for name, _local, _radius in spheres], dtype=np.int64)
        self._sphere_local = np.array([np.append(local, 1.0) for _name, local, _radius in spheres]).reshape(-1, 4)
        balls = [(index_of[bone], index, radius) for bone, index, radius in sphere_pairs]
        holder_names = []
        made = []
        count = len(bones) if segments is None else len(segments.groups)
        for shell, needs in shells:
            if segments is not None:
                needs = self._segment_needs(bones, needs)
            if shell.bone_name not in holder_names:
                holder_names.append(shell.bone_name)
            tip, mid = np.full(count, np.nan), np.full(count, np.nan)
            samples = []
            for name, keep in needs.items():
                index = index_of.get(name)
                if index is None:
                    continue
                tip[index], mid[index] = keep[0], keep[1]
                for offset, gap in keep[2]:
                    samples.append((index, tuple(offset), gap))
            made.append(spring_solver.Shell(shell.depth, holder_names.index(shell.bone_name), tip, mid, samples))
        self._holder_rows = np.array([position[name] for name in holder_names], dtype=np.int64)
        self.collider_set = spring_solver.Colliders(capsule_pairs, balls, made, obstacles=self.obstacles)

    def _segment_needs(self, bones, needs):
        """A shell's needs per bone, per segment instead (W-04): the tip's of its last bone, the smallest gap of its
        bones for its middle, and every bone's mesh points in the segment's frame."""
        segments = self.segments
        out = {}
        for segment, group in enumerate(segments.groups):
            last = bones[group[-1]].name
            if last not in needs:
                continue
            gaps = [value for index in group if bones[index].name in needs
                    for value in needs[bones[index].name][:2]]
            to_segment = segments.rest[segment].inverted()
            samples = []
            for index in group:
                bone = bones[index]
                for offset, gap in needs.get(bone.name, (0, 0, []))[2]:
                    point = bone.bone.matrix_local @ Vector(offset)
                    samples.append((tuple(to_segment @ point), gap))
            out[last] = [needs[last][0], min(gaps), samples]
        return out

    # ---------------------------------------------------------- frames
    def _read(self):
        """The pose of this frame as spring_solver.Pose, and each bone's animated basis rotation (quaternion)."""
        rig = self.rig
        flat = np.empty(self._pose_count * 16, dtype=np.float32)
        rig.pose.bones.foreach_get("matrix", flat)
        # Blender hands matrices over column by column
        matrices = flat.astype(float).reshape(-1, 4, 4).transpose(0, 2, 1)
        world = np.array(rig.matrix_world)
        own = matrices[self._bone_rows]
        roots = np.array([world @ (matrices[row] if row >= 0 else np.eye(4)) for row in self._root_rows])
        roots = roots.reshape(-1, 4, 4)
        caps = matrices[self._capsule_rows]
        heads = caps[:, :3, 3]
        tails = heads + caps[:, :3, 1] * self._capsule_lengths[:, None]
        capsules = np.stack((heads, tails), axis=1) @ world[:3, :3].T + world[:3, 3]
        if len(self._sphere_rows):
            spheres = (np.einsum("nij,nj->ni", matrices[self._sphere_rows], self._sphere_local)[:, :3]
                       @ world[:3, :3].T + world[:3, 3])
        else:
            spheres = np.zeros((0, 3))
        holders = world[None] @ matrices[self._holder_rows] if len(self._holder_rows) else np.zeros((0, 4, 4))
        fine = world[None] @ own
        if self.segments is None:
            return spring_solver.Pose(roots, fine, capsules, spheres, holders), self._own_rotations()
        rigid = self.segments.rigid(fine, self._lengths)
        return SegmentPose(roots, rigid, capsules, spheres, holders, fine), self._own_rotations()

    def _own_rotations(self):
        """(B,4) each baked bone's own rotation as animated (its rotation channels, in whatever mode it uses)."""
        bones = self.rig.pose.bones
        out = np.empty((len(self._bone_rows), 4))
        for prop, size, rows, convert in self._rotation_reads:
            flat = np.empty(self._pose_count * size, dtype=np.float32)
            bones.foreach_get(prop, flat)
            values = flat.astype(float).reshape(-1, size)
            for sim_rows, pose_rows, order in rows:
                out[sim_rows] = convert(values[pose_rows], order)
        return out

    def step(self, frame):
        """Simulate every part's chains up to `frame` (the scene is on that frame). The first frame starts the solver
        from the second before it (begin_steps; run here at once when no job ran it first)."""
        if self.stepped == 0 and self._preroll is None:
            for _pause in self.begin_steps(frame):
                pass
            bake.set_frame(self.scene, frame)
        started = time.perf_counter()
        pose, basis = self._read()
        if self.stepped == 0:
            held, history = self._preroll
            if held:   # the solver settles on this pose (its own pre-roll)
                self._cover(pose)
                self._history = history
                self._done(frame, pose, basis, self.solver.start(pose, frame))
                self.preroll_seconds += time.perf_counter() - started
            else:      # begin_steps went through the second before
                self._advance(frame, pose, basis)
        else:
            self._advance(frame, pose, basis)
        self.step_seconds += time.perf_counter() - started

    _PREROLL_CHUNK = 8   # frames of the second before read (or simulated) per job step

    def begin_steps(self, frame):
        """Get the solver's start at the bake's first frame `frame` from what the animation does in the
        PREROLL_SECONDS before it, as job steps (a pause every _PREROLL_CHUNK frames: J3, a tick stays short); the
        scene is left elsewhere, the caller puts it on `frame` before step(frame).

        The frame before, the one half a second before and the one a second before are read first. Where they hold
        one pose (keys that start at the first frame, the usual case; Make Walk's lead-in key on the frame before the
        walk, W-10) or the body is cut into the first frame (_cut), the second before is not simulated: step() settles
        the solver on the first pose and the hair starts with the body's speed there (spring_solver.Solver.start: a
        walk from standing has a still first step, a cut into a dance its speed).
        Where the animation moves before it (a bake of the preview range, a re-bake from the middle of a walk), the
        second is read and simulated (from its last cut on, if it has one), so the hair goes on with the motion it
        had instead of starting again (L-spring2; the frames before are not keyed). Reading frames is frame stepping
        (pass_seconds), not simulation."""
        scene = self.scene
        count = int(round(spring_solver.PREROLL_SECONDS * self.solver.fps))
        read = {}

        def pose_at(at):
            if at not in read:
                bake.set_frame(scene, at)
                read[at] = self._read()[0]
            return read[at]

        first = pose_at(frame)
        # held: the animation holds one pose before the first frame (the frame before, the one half a second before
        # and the one a second before are the same pose), or the body is cut into the first frame (_cut: faster than
        # the solver's CARRY_SPEED; on Changli the arms come 0.5 m from it in a frame). There is no motion to carry on
        # from, so the hair starts settled on the first frame's pose, with the body's speed from there (the rule of
        # damped_track._held). W-10: that holds when the first frame differs from the held pose too. Make Walk keys
        # the pose it started from on the frame before the walk and the body steps into the walk's first pose within
        # that frame. From the rest pose that step is mostly a cut already (Yvonne at 30 fps: a strand bone 6.0 m/s,
        # Kay at 60 fps 11.7), but at a lower frame rate or from a pose near the walk's first one it is slower: the
        # second before was simulated over it and whipped the strands in the first frames (Yvonne at 24 fps, 4.8 m/s:
        # her sleeves turned 7 degrees per 1/60 s on the first frame, 10.3 in the first 0.3 s against the walk's p99
        # of 7.2; w_10: a 25 cm lock 23 against 9.5). A first frame the animation moves into after moving before is
        # simulated.
        previous = pose_at(frame - 1) if count >= 1 else None
        held = count < 1 or _cut(previous, first, self.solver.fps) or (
            _same_pose(previous, pose_at(frame - count)) and _same_pose(previous, pose_at(frame - (count + 1) // 2)))
        if held:
            # the jump check sees the first pose held before it too (not the other shot before a cut)
            self._history = []
            for _held_frame in range(2):
                self._remember(first)
            self._preroll = (True, self._history)
            return
        before = []
        for back in range(count, 0, -1):
            before.append((frame - back, pose_at(frame - back)))
            if back % self._PREROLL_CHUNK == 0:
                yield
        cuts = [index for index in range(1, len(before))
                if _cut(before[index - 1][1], before[index][1], self.solver.fps)]
        if cuts:   # the second is simulated from the last cut in it on
            before = before[cuts[-1]:]
        started = time.perf_counter()
        first_at, first_pose = before[0]
        self._cover(first_pose)
        self.solver.start(first_pose, first_at, until=frame)
        self.solver.frame_done()
        self._history = []
        self._remember(first_pose)
        for number, (at, earlier) in enumerate(before[1:], 1):
            self._cover(earlier)
            for between, sub in self._inbetweens(earlier, at):
                self.solver.advance(between, sub)
            self.solver.advance(earlier, at)
            self.solver.frame_done()
            self._remember(earlier)
            if number % self._PREROLL_CHUNK == 0:
                spent = time.perf_counter() - started
                self.step_seconds += spent
                self.preroll_seconds += spent
                yield
                started = time.perf_counter()
        spent = time.perf_counter() - started
        self.step_seconds += spent
        self.preroll_seconds += spent
        self._preroll = (False, None)

    def _cover(self, pose):
        if self.obstacles is not None and len(pose.rigid):
            heads = pose.rigid[:, :3, 3]   # the objects near where the strands can reach this frame (R8)
            self.obstacles.cover(heads.min(axis=0) - self._reach, heads.max(axis=0) + self._reach)

    def _advance(self, frame, pose, basis):
        self._cover(pose)
        for between, at in self._inbetweens(pose, frame):
            self.solver.advance(between, at)
        self._done(frame, pose, basis, self.solver.advance(pose, frame))

    def _done(self, frame, pose, basis, out):
        self.solver.frame_done()
        self.clamped += int(out.clamped.sum())
        self.contacts += int(out.contacts.sum())
        deltas = out.deltas
        if self.segments is not None:
            deltas = self.segments.deltas(pose.fine, out.heads, out.tips)
        self._outputs.append((frame, deltas, basis))
        self._remember(pose)
        self.stepped += 1

    def _remember(self, pose):
        """Add this frame's chain roots to the last three the jump check looks at (_inbetweens)."""
        history = self._history or []
        found = self._checked if self._checked is not None and self._checked[0] is pose.roots else None
        entry = found[1] if found is not None else _Roots(pose.roots, history[-1] if history else None)
        self._checked = None
        self._history = history[-2:] + [entry]

    def _inbetweens(self, pose, frame):
        """Sub-frame poses for a frame in which the body jumps (a CONSTANT key, a cut in the root motion): the solver
        interpolates between frames, which would spread the jump over a whole frame, so a jump would hit the hair
        harder at 60 fps than at 24. Such a frame is read at every solver step instead, and the jump happens within
        one step at every frame rate.

        A frame is checked when a chain root moves (or turns) in it more than _JUMP_MOVE (_JUMP_TURN) beyond
        _JUMP_GROWTH times its moves in the two frames before: a jump comes out of what was before it, while a fast
        smooth motion moves a root about as much from one frame to the next (the shins of a walk used to have a third
        of all frames read three more times: L-spring2). The frames before the first one are those the pre-roll read
        (_begin), so a jump at the second frame is found too. A checked frame is read in
        between only when its middle is off the straight line between its ends by _STRAIGHT and _STRAIGHT_SHARE of its
        move, or its turn is not half done there: otherwise the straight line is what the solver interpolates anyway."""
        history = self._history or []
        if len(history) < 2 or not len(pose.roots):
            return []
        last = history[-1]
        now = _Roots(pose.roots, last)
        self._checked = (pose.roots, now)   # _remember takes it over (worked out once per frame)
        now_at, last_at = now.at, last.at
        moved, turn = now.move, now.turn
        before_move = np.zeros(len(moved))
        before_turn = np.zeros(len(moved))
        for newer in history[1:]:   # the moves between the frames before (each worked out when it was read)
            before_move = np.maximum(before_move, newer.move)
            before_turn = np.maximum(before_turn, newer.turn)
        jumped = (moved > _JUMP_MOVE + _JUMP_GROWTH * before_move) | (turn > _JUMP_TURN + _JUMP_GROWTH * before_turn)
        if not jumped.any():
            return []
        scene = self.scene
        middle_frame = frame - 0.5
        bake.set_frame(scene, middle_frame)
        middle, _basis = self._read()
        straight = (last_at + now_at) / 2.0
        off = np.linalg.norm(middle.roots[:, :3, 3] - straight, axis=1)
        bent = (off > np.maximum(_STRAIGHT, _STRAIGHT_SHARE * moved)) | (
            _turn_between(spring_solver.rotations(middle.roots)[0], now.rotation) > turn / 2.0 + _JUMP_TURN / 4.0)
        found = []
        if (bent & jumped).any():
            steps = max(int(round(self.solver.step_rate / self.solver.fps)), 1)
            for index in range(1, steps):
                at = frame - 1.0 + index / steps
                bake.set_frame(scene, at)
                found.append((self._read()[0], at))
        bake.set_frame(scene, frame)
        return found

    def finish(self):
        """Turn the simulated frames into samples: bone name -> [(frame, Quaternion)] inside its part's frames, each
        the bone's animated rotation followed by its spring (basis ⊗ delta), on the near side of the last one."""
        bones = self.bones
        windows = self._windows
        if not self._outputs:
            return
        frames = np.array([frame for frame, _deltas, _own in self._outputs], dtype=float)
        deltas = np.array([d for _frame, d, _own in self._outputs])     # (F, B, 4)
        own = np.array([o for _frame, _d, o in self._outputs])          # (F, B, 4)
        # every bone's own animated rotation, then its spring in its own frame (Q-12: on top of the hair's keys)
        totals = spring_solver.q_multiply(own.reshape(-1, 4), deltas.reshape(-1, 4)).reshape(own.shape)
        for index, bone in enumerate(bones):
            first, last = windows[index]
            inside = (frames >= first - 1e-6) & (frames <= last + 1e-6)
            total = spring_solver.q_continuous(totals[inside, index])
            total /= np.linalg.norm(total, axis=1, keepdims=True)
            self.sample_arrays[bone.name] = (frames[inside], total)
            self.animated[bone.name] = (frames[inside], own[inside, index])
        self._samples = None

    @property
    def samples(self):
        """bone name -> [(frame, Quaternion)], from sample_arrays (built on first use: the spring layer reads the
        arrays, write_spring and Magic these lists)."""
        if self._samples is None:
            self._samples = {name: [(float(frame), Quaternion(q)) for frame, q in zip(at.tolist(), quats.tolist())]
                             for name, (at, quats) in self.sample_arrays.items()}
        return self._samples

    @property
    def ms_per_frame(self):
        """Milliseconds of simulation per frame, the one-time pre-roll included."""
        return 1000.0 * self.step_seconds / self.stepped if self.stepped else 0.0

    @property
    def ms_per_frame_steady(self):
        """Milliseconds of simulation per frame after the first (the pre-roll left out)."""
        if self.stepped < 2:
            return self.ms_per_frame
        return 1000.0 * (self.step_seconds - self.preroll_seconds) / (self.stepped - 1)


@contextmanager
def _sampling(rig, sim):
    """While a bake steps the frames, the baked bones show the hair's own animation and nothing that is a spring
    already (Q-12, SECONDARY-08): the spring layer is muted, the Breeze drivers on these bones are muted, and keys
    that an older Make Spring or Magic's hair part (ledger features FEATURE and _HELD_OUT) keyed into the rig's own
    action are taken out for the time of the bake. A bone left without rotation keys shows its pose from before the
    spring (the layer record keeps it; a bone only an older spring keyed rests, as that spring's Clear left it). An
    unkeyed axis-angle bone is baked as a quaternion (sim.changed_modes; write_layer switches it). Sets sim.rest
    ({data path: pose} of the unkeyed bones). Everything is put back exactly afterwards, also after Esc or an error."""
    bones = sim.bones
    paths = {bone.path_from_id(prop) for bone in bones for prop in _ROTATION_PROPS}
    animation = rig.animation_data
    drivers = [curve for curve in (list(animation.drivers) if animation is not None else [])
               if curve.data_path in paths]
    muted = [(curve, curve.mute) for curve in drivers]
    track = layer_track(rig)
    track_mute = track.mute if track is not None else False
    posed = [(bone, bone.rotation_mode, tuple(bone.rotation_quaternion), tuple(bone.rotation_euler),
              tuple(bone.rotation_axis_angle)) for bone in bones]
    first_layer = LAYER_RECORD not in rig and track is None
    recorded = first_layer and any("start" in (entry or {}) for entry in _spring_records(rig).values())
    features = [feature for feature in (FEATURE,) + _HELD_OUT if feature in keyops.features(rig)]
    poses = layer_record(rig).get("rest", {})
    held = None
    try:
        for curve in drivers:
            curve.mute = True
        if track is not None:
            track.mute = True
        had_keys = {bone.name: any(_keyed_channels(rig, bone, prop)[0] for prop in _ROTATION_PROPS) for bone in bones}
        if features or recorded:
            held = keyops.hold(rig)   # the ledger too: put back afterwards, so Esc changes nothing
            if recorded:   # spring keys from before the ledger (S1-20) are the spring's, not the hair's own
                adopt_legacy(rig, [part.name for part in sim.parts])
            features = [feature for feature in (FEATURE,) + _HELD_OUT if feature in keyops.features(rig)]
            for feature in features:
                keyops.clear_owned(rig, feature, paths=paths)
        sim.rest, sim.changed_modes = {}, {}
        for bone in bones:
            prop = rotation_prop(bone)
            if _keyed_channels(rig, bone, prop)[0]:
                continue
            path = bone.path_from_id(prop)
            if path in poses:
                value = tuple(poses[path])
            elif features and had_keys[bone.name]:
                value = _rest_value(prop)   # only a spring keyed it: it rests, as that spring's Clear left it
            else:
                value = tuple(getattr(bone, prop))
            setattr(bone, prop, value)
            if prop == "rotation_axis_angle":
                quaternion = Quaternion(value[1:], value[0]) if any(value[1:]) else Quaternion()
                sim.changed_modes[bone.name] = bone.rotation_mode
                bone.rotation_mode = "QUATERNION"
                bone.rotation_quaternion = quaternion
                sim.rest[bone.path_from_id("rotation_quaternion")] = tuple(quaternion)
            else:
                sim.rest[path] = tuple(value)
        yield
    finally:
        if held is not None:
            try:
                keyops.put_back(held)
            finally:
                keyops.release(held)
        for bone, mode, quaternion, euler, axis_angle in reversed(posed):
            bone.rotation_mode = mode   # converts the values: set them again after it
            bone.rotation_quaternion = quaternion
            bone.rotation_euler = euler
            bone.rotation_axis_angle = axis_angle
        if track is not None:
            track.mute = track_mute
        for curve, mute in reversed(muted):
            curve.mute = mute


_SCAN_CHUNK = 15000   # vertices read per job step (about 40 ms): Blender redraws between them


def spring_steps(scene, rig, parts, *, text="frame", skip=()):
    """The steps of a spring job: colliders, one frame per step with every mesh hidden, then the samples. Returns the
    finished Spring; nothing is written (write_layer() or write_spring() does that in the job's commit). skip: bones
    left out."""
    Progress = jobs.Progress
    sim = Spring(scene, rig, parts, skip)
    if not sim.parts:
        return sim
    total = len(sim.frames)
    for _pause in sim.prepare_steps(chunk=_SCAN_CHUNK):
        yield Progress(0, total, "getting the colliders ready")
    clock = time.perf_counter
    with bake.stepping(scene, [rig]), _sampling(rig, sim):
        if sim.frames:   # the second before the first frame (sim.begin_steps), in short steps
            started = clock()
            for _pause in sim.begin_steps(sim.frames[0]):
                sim.pass_seconds["main"] += clock() - started
                yield Progress(0, total, "%s %d (the second before)" % (text, sim.frames[0]))
                started = clock()
            sim.pass_seconds["main"] += clock() - started
        for done, frame in enumerate(sim.frames, 1):
            started = clock()
            bake.set_frame(scene, frame)
            sim.step(frame)
            sim.pass_seconds["main"] += clock() - started
            yield Progress(done, total, "%s %d" % (text, frame))
    sim.finish()
    return sim


def spring_span(sim):
    """(first, last) frame the parts of a finished Spring cover."""
    return min(part.start for part in sim.parts), max(part.end for part in sim.parts)


def write_spring(rig, sim, feature=FEATURE, *, thin=True):
    """Key the simulated rotations, owned by `feature`: inside each part's frames the curves hold only these keys
    (other keys there are kept aside by keyops and come back on Clear). Returns the number of bones keyed.
    thin: with the D-5 option off (keyops.keeps_every_frame), keep only the keys the swing needs (Q-06) now; False
    leaves that to the caller (secondary.rebake_spring_steps thins as job steps)."""
    if not sim.parts:
        return 0
    adopt_legacy(rig, [part.name for part in sim.parts], feature)
    writer = keyops.Writer(rig, feature)
    count = 0
    for part in sim.parts:
        window = (part.start, part.end)
        for bone in part.bones:
            samples = sim.samples.get(bone.name)
            if not samples:
                continue
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = samples[0][1]   # as before: the bone shows the first sample right away
            path = _rotation_path(bone)
            frames = [frame for frame, _rotation in samples]
            for index in range(4):
                writer.keys(path, index, frames, [rotation[index] for _frame, rotation in samples], displace=window)
            count += 1
    writer.commit()
    if thin and not keyops.keeps_every_frame(sim.scene):   # D-5 (Q-06); the ledger stays, so Clear is exact
        keyops.thin_owned(rig, feature, frame_range=spring_span(sim))
    return count


# ---------------------------------------------------------------- Q-12: the spring as a layer over the hair's animation
# Make Spring used to delete the hair's own rotation keys in its frames and spring toward the rest shape (audit
# SECONDARY-08), so a flip Kyoushvi keyed by hand was gone after Make Spring or after any automatic re-bake. Now the
# target of the bake is the hair as animated (its own keys and pose), and Make Spring writes what it adds on top of
# that into an NLA layer of its own (track LAYER_TRACK, blend Combine), never into the rig's action: the hair's keys
# stay bit for bit as they are, and Clear Spring is the layer going away.
#
# Combine multiplies quaternions as lower ⊗ upper, and the rig's own action is evaluated last (on top of every NLA
# track), so what shows is layer ⊗ action. For a bone whose rotation is keyed the layer holds R ⊗ A⁻¹ (R: the sprung
# rotation, A: the bone's own animated rotation), Euler bones the difference of the angles (Combine adds them). A bone
# with no rotation keys gets no value from the action at all (Blender then writes the layer's value alone), so its
# layer holds R itself, and its pose from before is kept in the layer record and given back by Clear. The layer holds
# (HOLD extrapolation) its first and last keys outside its frames: those are the identity (keyed bones) or the bone's
# own pose (unkeyed ones), one frame outside each part's frames.
#
# Breeze (the sway) is a driver on the quaternion's X channel, which would overwrite the sprung rotation; on a bone in
# the layer it is part of the layer instead (R ⊗ W, W the sway's rotation), and its driver comes back when the bone
# leaves the layer. Make Sway / Clear Sway on sprung hair change the layer in place (no bake): spring ⊗ sway.
LAYER_TRACK = "Animate Spring"     # the NLA track of the spring layer
LAYER_RECORD = "ky_spring_layer"   # on the rig, JSON: the action's blend before, the parts' frames, poses, modes
_LAYER_STRIP = "Spring"
_ROTATION_PROPS = ("rotation_quaternion", "rotation_euler", "rotation_axis_angle")
_HELD_OUT = ("magic.hair",)        # ledger features whose hair keys are a spring already (Magic's hair part)
_WAVE = "ky_sway_wave"             # on a pose bone with Breeze: [X amplitude, radians per second, phase]


def rotation_prop(bone):
    """The rotation property a pose bone uses in its rotation mode."""
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
        bone.rotation_mode, "rotation_euler")


def layer_track(rig):
    """The spring layer's NLA track on the rig, or None."""
    animation = rig.animation_data if rig is not None else None
    return animation.nla_tracks.get(LAYER_TRACK) if animation is not None else None


def _layer_strip(rig):
    track = layer_track(rig)
    return track.strips[0] if track is not None and len(track.strips) and track.strips[0].action else None


def _layer_bag(rig):
    """(action, slot, channelbag) of the spring layer, or (None, None, None)."""
    strip = _layer_strip(rig)
    if strip is None:
        return None, None, None
    action, slot = strip.action, strip.action_slot
    for layer in action.layers:
        for action_strip in layer.strips:
            bag = action_strip.channelbag(slot) if slot is not None else None
            if bag is not None:
                return action, slot, bag
    return action, slot, None


def layer_record(rig):
    """The spring layer's record (a dict; empty without a layer)."""
    text = rig.get(LAYER_RECORD) if rig is not None else None
    return json.loads(text) if text else {}


def _save_record(rig, record):
    if record:
        rig[LAYER_RECORD] = json.dumps(record, sort_keys=True)
    elif LAYER_RECORD in rig:
        del rig[LAYER_RECORD]


def layer_bones(rig):
    """Names of the bones the spring layer moves."""
    _action, _slot, bag = _layer_bag(rig)
    if bag is None:
        return set()
    names = set()
    for curve in bag.fcurves:
        name, rest = keyops.split_bone_path(curve.data_path)
        if name is not None and rest.lstrip(".") in _ROTATION_PROPS:
            names.add(name)
    return names


def layer_parts(rig):
    """{part: (first, last)} frames the spring layer covers per part."""
    return {part: (int(span[0]), int(span[1])) for part, span in layer_record(rig).get("parts", {}).items()}


def layer_keys(rig, names=None):
    """Keys in the spring layer (of the bones in `names`, or all): what Clear Spring takes out."""
    _action, _slot, bag = _layer_bag(rig)
    if bag is None:
        return 0
    count = 0
    for curve in bag.fcurves:
        name, _rest = keyops.split_bone_path(curve.data_path)
        if names is None or name in names:
            count += len(curve.keyframe_points)
    return count


def _user_blend(rig):
    """How the rig's action blends for the user (another Animate layer may have made it Combine already)."""
    from setup_wizard.kyoushvi import walk_generator
    return walk_generator.user_blend(rig)


def _other_layers(rig):
    animation = rig.animation_data
    return [track.name for track in (animation.nla_tracks if animation is not None else [])
            if track.name.startswith("Animate") and track.name != LAYER_TRACK]


def _keyed_channels(rig, bone, prop=None):
    """(keyed, missing): indices of the bone's rotation channels with and without keys in the rig's action."""
    prop = prop or rotation_prop(bone)
    path = bone.path_from_id(prop)
    size = len(getattr(bone, prop))
    keyed, missing = [], []
    for index in range(size):
        curve = keyops.find_fcurve(rig, path, index)
        (keyed if curve is not None and len(curve.keyframe_points) else missing).append(index)
    return keyed, missing


class _Channels:
    """One bone's rotation as the layer sees it: its property, whether the rig's action keys it, its own value at a
    frame (A), and the conversions between the rotation that shows (R) and the layer's values."""

    def __init__(self, rig, bone, rest=None):
        self.rig, self.bone = rig, bone
        self.mode = bone.rotation_mode
        self.prop = rotation_prop(bone)
        self.path = bone.path_from_id(self.prop)
        keyed, missing = _keyed_channels(rig, bone, self.prop)
        self.keyed = bool(keyed) and not missing
        self.curves = [keyops.find_fcurve(rig, self.path, index) for index in range(len(getattr(bone, self.prop)))]
        self.rest = rest if rest is not None else tuple(getattr(bone, self.prop))

    @property
    def size(self):
        return 4 if self.prop == "rotation_quaternion" else 3

    def own(self, frame):
        """The bone's own channel values at `frame` (its keys, or its pose)."""
        if not self.keyed:
            return tuple(self.rest)
        return tuple(curve.evaluate(frame) for curve in self.curves)

    def _as_quaternion(self, values):
        if self.prop == "rotation_quaternion":
            return Quaternion(values).normalized()
        return Euler(values, self.mode).to_quaternion()

    def identity(self):
        """The layer value that leaves the bone as its own animation has it (outside the layer's frames)."""
        if self.keyed:
            return (1.0, 0.0, 0.0, 0.0) if self.size == 4 else (0.0, 0.0, 0.0)
        return tuple(self.rest)

    def values(self, frames, totals):
        """Layer values (one row per frame) that make the bone show `totals` (Quaternions or an (F,4) array) at
        `frames`."""
        if self.size == 4:   # in numpy, one row per frame (L-spring2: the per-frame mathutils loop)
            totals = np.array([tuple(q) for q in totals] if not isinstance(totals, np.ndarray) else totals,
                              dtype=float).reshape(-1, 4)
            if self.keyed:
                own = np.array([self.own(frame) for frame in frames], dtype=float).reshape(-1, 4)
                own /= np.linalg.norm(own, axis=1, keepdims=True)
                totals = spring_solver.q_multiply(totals, spring_solver.q_inverse(own))   # total ⊗ own⁻¹
            return [tuple(row) for row in spring_solver.q_continuous(totals).tolist()]
        rows, previous = [], None   # Euler: each frame compatible with the one before
        for frame, total in zip(frames, totals):
            if not isinstance(total, Quaternion):
                total = Quaternion(tuple(total))
            own = self.own(frame)
            near = Euler(own if self.keyed else (previous or own), self.mode)
            euler = total.to_euler(self.mode, near)
            row = tuple(e - o for e, o in zip(euler, own)) if self.keyed else tuple(euler)
            rows.append(row)
            previous = row
        return rows

    def shown(self, frame, layer_values):
        """The rotation that shows at `frame` for these layer values."""
        if self.size == 4:
            layer = Quaternion(layer_values).normalized()
            return layer @ self._as_quaternion(self.own(frame)) if self.keyed else layer
        values = [a + b for a, b in zip(layer_values, self.own(frame))] if self.keyed else list(layer_values)
        return Euler(values, self.mode).to_quaternion()


def _layer_curves(bag, channels, ensure):
    found = []
    for index in range(channels.size):
        curve = bag.fcurves.find(channels.path, index=index)
        if curve is None and ensure:
            curve = bag.fcurves.new(channels.path, index=index, group_name=channels.bone.name)
        found.append(curve)
    return found


def _curve_rows(curve):
    count = len(curve.keyframe_points)
    co = np.empty(count * 2)
    curve.keyframe_points.foreach_get("co", co)
    return co[0::2], co[1::2]


def _rebuild_strip(rig, action, slot):
    """One strip over every key of the layer action, Combine, holding its ends; the track on top of the NLA stack."""
    animation = rig.animation_data
    old = layer_track(rig)
    mute = old.mute if old is not None else False
    if old is not None:
        animation.nla_tracks.remove(old)
    first, _last = action.frame_range
    track = animation.nla_tracks.new()
    track.name = LAYER_TRACK
    track.mute = mute
    strip = track.strips.new(_LAYER_STRIP, int(math.floor(first + 1e-6)), action)
    strip.action_slot = slot
    strip.action_frame_start = strip.frame_start   # the action's own frame numbers, 1:1
    strip.blend_type = "COMBINE"
    strip.extrapolation = "HOLD"
    animation.action_blend_type = "COMBINE"   # the rig's own action goes on top of the layer
    return strip


def _new_layer(rig):
    action = bpy.data.actions.new("Animate Spring " + rig.name)
    slot = action.slots.new(id_type="OBJECT", name=rig.name)
    bag = action.layers.new(_LAYER_STRIP).strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    return action, slot, bag


def _wave_frames(record, part):
    span = record.get("parts", {}).get(part)
    return (int(span[0]), int(span[1])) if span else None


def _part_of(rig, bone_name):
    for part in PARTS:
        if any(bone.name == bone_name for chain in chains(rig, part) for bone in chain):
            return part
    return None


def write_layer(rig, sim, scene=None, *, thin=True):
    """Write a finished Spring (spring_steps) as the spring layer: each part's frames are replaced, the layer's other
    frames are kept. Keys an older Make Spring baked into the rig's own action go over these frames (the keys they
    covered come back). thin: with the D-5 option off (keyops.keeps_every_frame), only the keys the swing needs are
    written (Q-06); False writes a key on every frame. Returns the number of bones written."""
    steps = write_layer_steps(rig, sim, scene, thin=thin)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def write_layer_steps(rig, sim, scene=None, *, thin=True):
    """write_layer() as job steps: with thinning on, one yield per bone group while a scratch copy of the layer is
    thinned (keyops.thin_fcurves_steps); the layer itself is written after the last yield, only with the kept keys.
    Before the first yield only the rig's own action and its pose bones change (what a character.Transaction puts
    back), so Esc at a yield leaves the layer, its NLA track and the Breeze drivers as they were. Returns the number
    of bones written."""
    if not sim.parts:
        return 0
    scene = scene or sim.scene or bpy.context.scene
    plan = _plan_layer(rig, sim, scene)
    keep = None
    if thin and not keyops.keeps_every_frame(scene):   # D-5 (Q-06)
        keep = yield from _thin_layer_steps(rig, plan)
    return _apply_layer(rig, sim, plan, keep)


class _LayerPlan:
    """What write_layer is about to write: the layer record as it will be saved, and one row per bone (part, bone,
    _Channels, frames, layer values per frame, whether its Breeze goes into the layer)."""

    def __init__(self, record):
        self.record = record
        self.bones = []


def _plan_layer(rig, sim, scene):
    """The first half of write_layer: the changes to the rig's own action and pose bones (older spring keys and Magic's
    hair keys over these frames, the channels a partly keyed bone lacks, an unkeyed axis-angle bone switched to
    quaternion) and the layer values of every bone. The layer, its track and the Breeze drivers are not touched."""
    if rig.animation_data is None:
        rig.animation_data_create()
    record = layer_record(rig)
    if layer_track(rig) is None or "blend" not in record:
        record["blend"] = _user_blend(rig)
    poses = record.setdefault("rest", {})
    for path, values in sim.rest.items():
        poses.setdefault(path, list(values))
    modes = record.setdefault("modes", {})
    for name, mode in sim.changed_modes.items():
        modes.setdefault(name, mode)
    # an older Make Spring keyed the rig's own action (ledger feature "spring"; before the ledger, the keys in the
    # frames its record names): those keys go over these frames, the keys they covered come back
    if layer_track(rig) is None and LAYER_RECORD not in rig:
        adopt_legacy(rig, [part.name for part in sim.parts])
    # Magic's hair part (ledger feature "magic.hair") is a spring too: over these frames the layer takes over from it,
    # as the spring keys did before Q-12 (they went on top of Magic's), so Undo Magic leaves the new spring alone
    for part in sim.parts:
        paths = {bone.path_from_id(prop) for bone in part.bones for prop in _ROTATION_PROPS}
        for feature in (FEATURE,) + _HELD_OUT:
            if feature in keyops.features(rig):
                keyops.clear_owned(rig, feature, frame_range=(part.start - 0.5, part.end + 0.5), paths=paths)
    plan = _LayerPlan(record)
    fps = timebase.fps(scene)
    arrays = getattr(sim, "sample_arrays", None)
    for part in sim.parts:
        for bone in part.bones:
            if arrays is not None:
                found = arrays.get(bone.name)
                frames, totals = (found[0].tolist(), found[1]) if found is not None and len(found[0]) else ([], [])
            else:
                samples = sim.samples.get(bone.name) or []
                frames, totals = [frame for frame, _q in samples], [q for _frame, q in samples]
            if not frames:
                continue
            if bone.name in sim.changed_modes and bone.rotation_mode == "AXIS_ANGLE":
                bone.rotation_mode = "QUATERNION"   # unkeyed: Combine knows quaternions (Clear switches it back)
                bone.rotation_quaternion = sim.rest[bone.path_from_id("rotation_quaternion")]
            if bone.rotation_mode == "AXIS_ANGLE":
                sim.skipped.append(bone.name)   # keyed in axis-angle: no layer can add to it
                continue
            _fill_channels(rig, bone, part.start)
            channels = _Channels(rig, bone, poses.get(bone.path_from_id(rotation_prop(bone))))
            wave = _wave_of(bone)
            if wave is not None:   # Breeze on sprung hair: part of the layer (spring ⊗ sway)
                totals = [Quaternion(tuple(q)) @ w for q, w in zip(totals, _wave_rotations(wave, frames, fps))]
            plan.bones.append((part, bone, channels, frames, channels.values(frames, totals), wave is not None))
    return plan


def _write_rows(bag, part, channels, frames, rows, kept=None):
    """Key one bone's layer values over the part's frames on `bag` (the layer's or a scratch copy's): the old keys in
    those frames go, an identity key holds each end that has no layer key beyond it. kept: {(data_path, index):
    {frame}} of the frames to key (the rest were thinned away), or None for every frame. Returns the curves."""
    curves = _layer_curves(bag, channels, ensure=True)
    frames = np.asarray(frames, dtype=float)
    rows = np.asarray(rows, dtype=float).reshape(len(frames), channels.size)
    identity = channels.identity()
    rounded = None
    for index, curve in enumerate(curves):
        keyops.remove_keys(curve, frame_range=(part.start - 0.5, part.end + 0.5))
        keyed, _values = _curve_rows(curve)
        chosen = slice(None)
        if kept is not None:
            wanted = kept.get((channels.path, index))
            if wanted is not None:
                if rounded is None:
                    rounded = [round(float(frame), 3) for frame in frames]
                chosen = np.array([frame in wanted for frame in rounded], dtype=bool)
        # the edge keys go in with the part's keys: one write (and one handle update) per curve instead of three
        # (L-spring2: the separate edge writes rewrote the whole curve twice, a tenth of Make Spring on Changli)
        before = [] if np.any(keyed < part.start - 0.5) else [float(part.start - 1)]
        after = [] if np.any(keyed > part.end + 0.5) else [float(part.end + 1)]
        keyops.write_curve(curve, np.concatenate((before, frames[chosen], after)),
                           np.concatenate(([identity[index]] * len(before), rows[chosen, index],
                                           [identity[index]] * len(after))))
    return curves


def _stage_layer(rig):
    """A scratch action to thin on: a copy of the spring layer's action (its keys outside the new frames shape the
    handles of the new ones), or an empty one. Returns (action, channelbag)."""
    action, slot, bag = _layer_bag(rig)
    if bag is not None:
        stage = action.copy()
        stage.name = "Animate Spring scratch"
        stage_slot = next(candidate for candidate in stage.slots if candidate.identifier == slot.identifier)
        for layer in stage.layers:
            for strip in layer.strips:
                found = strip.channelbag(stage_slot)
                if found is not None:
                    return stage, found
        return stage, stage.layers[0].strips[0].channelbag(stage_slot, ensure=True)
    stage = bpy.data.actions.new("Animate Spring scratch")
    stage_slot = stage.slots.new(id_type="OBJECT", name=rig.name)
    return stage, stage.layers.new(_LAYER_STRIP).strips.new(type="KEYFRAME").channelbag(stage_slot, ensure=True)


def _thin_layer_steps(rig, plan):
    """D-5 (Q-06) for the spring layer: key the plan on a scratch copy of the layer, thin each part's frames there
    (keyops.thin_fcurves_steps, one yield per bone group), and read which frames stayed. The scratch action is
    removed again, also on Esc. Returns {(data_path, index): {frame}} for _write_rows."""
    stage, bag = _stage_layer(rig)
    name = stage.name
    try:
        written = {}
        orders = {}
        for part, _bone, channels, frames, rows, _wave in plan.bones:
            written.setdefault(part.name, (part, []))[1].extend(_write_rows(bag, part, channels, frames, rows))
            if channels.prop == "rotation_euler":
                orders[channels.path] = channels.mode
        for part, curves in written.values():
            yield from keyops.thin_fcurves_steps(curves, frame_range=(part.start, part.end),
                                                 rotation_mode=lambda path: orders.get(path, "XYZ"))
        kept = {}
        for part, _bone, channels, _frames, _rows, _wave in plan.bones:
            for index, curve in enumerate(_layer_curves(bag, channels, ensure=False)):
                keyed, _values = _curve_rows(curve)
                inside = keyed[(keyed > part.start - 0.5) & (keyed < part.end + 0.5)]
                kept[(channels.path, index)] = {round(float(frame), 3) for frame in inside}
        return kept
    finally:
        scratch = bpy.data.actions.get(name)
        if scratch is not None:
            bpy.data.actions.remove(scratch)


def _apply_layer(rig, sim, plan, kept=None):
    """The second half of write_layer: key the plan into the spring layer (only the `kept` frames when thinned), move
    Breeze into it, put the layer's track on top and save the record. Returns the number of bones written."""
    record = plan.record
    action, slot, bag = _layer_bag(rig)
    if bag is None:
        action, slot, bag = _new_layer(rig)
    for part in sim.parts:
        record.setdefault("parts", {})[part.name] = _union(record.get("parts", {}).get(part.name),
                                                          (part.start, part.end))
    for part, bone, channels, frames, rows, wave in plan.bones:
        if wave:
            _remove_wave_driver(rig, bone)   # the layer holds spring ⊗ sway now
        _write_rows(bag, part, channels, frames, rows, kept)
    _rebuild_strip(rig, action, slot)
    _save_record(rig, record)
    return len(plan.bones)


def _union(span, other):
    if not span:
        return [int(other[0]), int(other[1])]
    return [int(min(span[0], other[0])), int(max(span[1], other[1]))]


def _fill_channels(rig, bone, frame):
    """A bone keyed on some of its rotation channels only: key the others once with their pose (owned by the spring,
    Clear takes them out), so Combine adds the layer to a whole rotation."""
    prop = rotation_prop(bone)
    keyed, missing = _keyed_channels(rig, bone, prop)
    if not keyed or not missing:
        return 0
    writer = keyops.Writer(rig, FEATURE)
    path = bone.path_from_id(prop)
    values = tuple(getattr(bone, prop))
    for index in missing:
        writer.keys(path, index, [float(frame)], [values[index]], group=bone.name)
    writer.commit()
    return len(missing)


def clear_layer(rig, parts, start=None, end=None):
    """Take the bones of `parts` out of the spring layer (only frames start..end when given). The layer goes when it
    holds nothing; the rig's action blends as before it then (unless another Animate layer is there). Bones without
    rotation keys get their pose from before back, Breeze its driver. Returns the keys removed."""
    action, slot, bag = _layer_bag(rig)
    record = layer_record(rig)
    if bag is None:
        if record and layer_track(rig) is None:
            _save_record(rig, {})
        return 0
    names = {bone.name for part in parts for chain in chains(rig, part) for bone in chain}
    partial = start is not None or end is not None
    removed = 0
    gone = set()
    for curve in list(bag.fcurves):
        name, _rest = keyops.split_bone_path(curve.data_path)
        if name not in names:
            continue
        if partial:
            removed += keyops.remove_keys(curve, frame_range=(-1e9 if start is None else start - 0.5,
                                                              1e9 if end is None else end + 0.5))
            if len(curve.keyframe_points):
                continue
        else:
            removed += len(curve.keyframe_points)
        bag.fcurves.remove(curve)
        gone.add(name)
    poses = record.get("rest", {})
    modes = record.get("modes", {})
    scene = bpy.context.scene
    for name in sorted(gone):
        bone = rig.pose.bones.get(name)
        if bone is None:
            continue
        if name in modes and not any(_keyed_channels(rig, bone, prop)[0] for prop in _ROTATION_PROPS):
            bone.rotation_mode = modes.pop(name)
        prop = rotation_prop(bone)
        path = bone.path_from_id(prop)
        keyed, _missing = _keyed_channels(rig, bone, prop)
        if not keyed:
            setattr(bone, prop, poses.get(path) or _rest_value(prop))
        for other in _ROTATION_PROPS:
            poses.pop(bone.path_from_id(other), None)
        wave = _wave_of(bone)
        if wave is not None and bone.rotation_mode == "QUATERNION":
            _add_wave_driver(rig, bone, wave, scene)   # Breeze plays live again
        elif wave is not None:   # a driver on an Euler bone's quaternion would do nothing: the Breeze goes with it
            for key in (_SWAY_TAG, _WAVE):
                if key in bone:
                    del bone[key]
    if not partial:
        for part in parts:
            record.get("parts", {}).pop(part, None)
    if len(bag.fcurves):
        _rebuild_strip(rig, action, slot)
        _save_record(rig, record)
        return removed
    rig.animation_data.nla_tracks.remove(layer_track(rig))
    if action.users == 0:
        bpy.data.actions.remove(action)
    if not _other_layers(rig):
        rig.animation_data.action_blend_type = record.get("blend", "REPLACE")
    _save_record(rig, {})
    return removed


def _rest_value(prop):
    return {"rotation_quaternion": (1.0, 0.0, 0.0, 0.0), "rotation_axis_angle": (0.0, 0.0, 1.0, 0.0)}.get(
        prop, (0.0, 0.0, 0.0))


def _recompose(rig, bones, change, scene=None):
    """Turn what the layer shows for `bones` by change(bone, frames) -> [Quaternion] (multiplied on the right, in the
    bone's own frame) on every whole frame of its part's frames and on the layer's keys there: a thinned layer (D-5,
    Q-06) has keys on few frames, and a change made only on those would lose the sway between them. Those bones then
    carry a key on every frame of the part. Returns the bones changed."""
    action, slot, bag = _layer_bag(rig)
    if bag is None:
        return 0
    record = layer_record(rig)
    poses = record.get("rest", {})
    spans = layer_parts(rig)
    done = 0
    for bone in bones:
        part = _part_of(rig, bone.name)
        span = spans.get(part)
        channels = _Channels(rig, bone, poses.get(bone.path_from_id(rotation_prop(bone))))
        curves = _layer_curves(bag, channels, ensure=False)
        if span is None or any(curve is None for curve in curves):
            continue
        keyed, _values = _curve_rows(curves[0])
        inside = {round(float(f), 3) for f in keyed if span[0] - 0.5 <= f <= span[1] + 0.5}
        if not inside:
            continue
        frames = sorted(inside | {float(f) for f in range(int(span[0]), int(span[1]) + 1)})
        current = [channels.shown(f, [curve.evaluate(f) for curve in curves]) for f in frames]
        totals = [q @ c for q, c in zip(current, change(bone, frames))]
        rows = channels.values(frames, totals)
        for index, curve in enumerate(curves):
            keyops.write_curve(curve, frames, [row[index] for row in rows])
        done += 1
    if done:
        _rebuild_strip(rig, action, slot)
    return done


# ---------------------------------------------------------------- Breeze (the sway) in seconds
def _wave_of(bone):
    """[X amplitude, radians per second, phase] of the bone's Breeze, or None. A sway made before Q-12 (frames in its
    driver's expression) is read from that expression at the scene's fps."""
    wave = bone.get(_WAVE)
    if wave is not None:
        return [float(v) for v in wave]
    if not bone.get(_SWAY_TAG):
        return None
    rig = bone.id_data
    animation = rig.animation_data
    curve = animation.drivers.find(bone.path_from_id("rotation_quaternion"), index=1) if animation else None
    found = _LEGACY_SWAY.match(curve.driver.expression) if curve is not None else None
    if found is None:
        return None
    amplitude, per_frame, phase = (float(v) for v in found.groups())
    return [amplitude, per_frame * timebase.fps(bpy.context.scene), phase]


_LEGACY_SWAY = re.compile(r"^\s*([-0-9.eE]+)\*sin\(frame\*([-0-9.eE]+)-([-0-9.eE]+)\)\s*$")


def _wave_rotations(wave, frames, fps):
    """The sway's rotation (W) at each frame: a turn about the bone's own X axis."""
    amplitude, omega, phase = wave
    out = []
    for frame in frames:
        x = amplitude * math.sin(frame / fps * omega - phase)
        out.append(Quaternion((1.0, x, 0.0, 0.0)).normalized())
    return out


def _add_wave_driver(rig, bone, wave, scene):
    curve = rig.driver_add(bone.path_from_id("rotation_quaternion"), 1)   # X: a swing across the bone
    driver = curve.driver
    driver.type = "SCRIPTED"
    for variable in list(driver.variables):
        driver.variables.remove(variable)
    for name, path in (("fps", "render.fps"), ("base", "render.fps_base")):
        variable = driver.variables.new()
        variable.name = name
        variable.type = "SINGLE_PROP"
        variable.targets[0].id_type = "SCENE"
        variable.targets[0].id = scene
        variable.targets[0].data_path = path
    # seconds = frame / (fps / base): the same sway at any frame rate (SECONDARY-03)
    driver.expression = "%.5f*sin(frame*base/fps*%.5f-%.3f)" % tuple(wave)
    return curve


def _remove_wave_driver(rig, bone):
    animation = rig.animation_data
    path = bone.path_from_id("rotation_quaternion")
    if animation is not None and animation.drivers.find(path, index=1) is not None:
        rig.driver_remove(path, 1)


def bake_spring(rig, scene, target, start, end, frequency, damping, gravity, collide=False, feature=FEATURE):
    """Simulate the target chains over the frame range and key their rotations now, into the rig's own action
    (owned by `feature` in the key ledger: Magic takes such keys over as its own). Returns bone count.
    frequency (Hz), damping (ratio), gravity (m/s²): a Feel, as in PRESETS (pass *PRESETS[name]).
    collide: keep the strands out of the body (capsules around its deform bones) and off the face.
    Bones in the spring layer (Make Spring, Q-12) are left out: their spring is there already.
    For Magic and scripts; inside a running job it runs as part of that job. Make Spring writes write_layer()."""
    physics_bones.file_unfiled(rig)   # also when called by Magic, Copy Motion or a re-bake, not only the button
    parts = [Part(part, (frequency, damping, gravity), start, end, collide) for part in target_parts(target)]
    # the bones in the spring layer have their spring there (Q-12): a second one in the action would double it
    sim = jobs.run_sync(spring_steps(scene, rig, parts, skip=layer_bones(rig)))
    count = write_spring(rig, sim, feature)
    scene.frame_set(scene.frame_current)
    return count


def _frames_text(start, end):
    return "frames %d-%d" % (start, end) if start != end else "frame %d" % start


def _record(context, rig, names, start, end):
    """What results.made() writes for Make Spring, with the frames the bake really covered."""
    from setup_wizard.kyoushvi import results, rig_settings
    scene = context.scene
    if rig_settings.shown(scene) == rig:
        rig_settings.flush(scene, rig)
    else:
        rig_settings.adopt(scene, rig)
    made = results.settings(scene, rig, results.SPRING)
    parts = results.spring_parts(rig)
    for name in names:
        if name in made:
            parts[name] = {"settings": made[name], "start": int(start), "end": int(end)}
    results.remember(rig, results.SPRING, parts)


def make_spring_job(context, rig, target=None, *, record=True, frame_range=None):
    """The Make Spring job for `rig`: hair and clothes of `target` with the panel's Feels, over bake_range(). record:
    note the result for the panel in the commit (the button's invoke; its execute is noted by results.py)."""
    scene = context.scene
    target = target or scene.ky_motion_target
    start, end = frame_range if frame_range is not None else bake_range(scene)
    collide = scene.ky_spring_collide
    parts = [Part(part, PRESETS[preset_for(scene, part)], start, end, collide,
                  limit=getattr(scene, "ky_spring_limit", collide),
                  method=getattr(scene, "ky_spring_method", "PHYSICS"),
                  softness=getattr(scene, "ky_spring_softness", SOFTNESS),
                  on_physics=getattr(scene, "ky_spring_after_physics", True))   # W-09
             for part in target_parts(target) if chains(rig, part)]
    names = [part.name for part in parts]

    def commit(commit_context, sim):
        with character.Transaction(commit_context, [rig], "Make Spring"):
            _switch_on(scene, target)
            count = write_layer(rig, sim, scene)   # Q-12: a layer over the hair's own keys (Breeze stays on top)
            done["skipped"] = list(sim.skipped)
            if record:
                _record(commit_context, rig, names, start, end)
        scene.frame_set(scene.frame_current)
        return count

    done = {"skipped": []}

    def summary(count):
        if done.get("engine") == "DAMPED":   # W-09 (round 2: after Physics, done["physics"] says which)
            first = {"PMX": "PMX physics", "SPRING": "Spring"}.get(done.get("physics"))
            text = "%sDamped Tracking baked on %d bones, %s" % (first + ", then " if first else "", count or 0,
                                                                _frames_text(start, end))
            kept = (done.get("report") or {}).get("kept")
            if kept:
                text += "; Limit Distance turned bones away from the face on %d bone-frames" % kept
        elif done.get("engine") == "PMX":
            text = "PMX physics baked on %d bones, %s" % (count or 0, _frames_text(start, end))
        else:
            text = "Spring baked on %d bones, %s" % (count or 0, _frames_text(start, end))
        if done.get("still"):
            text += "; %d clothes bones with no PMX physics follow the body, as in MMD" % done["still"]
        if done.get("fallback"):
            text += "; %s, so Animate's spring was used" % done["fallback"]
        if done["skipped"]:
            text += "; %d bones keyed in axis-angle rotation were left out (%s)" % (
                len(done["skipped"]), ", ".join(done["skipped"][:3]))
        return text

    return jobs.Job("Make Spring", engine_steps(scene, rig, parts, done), commit=commit, summary=summary,
                    total=end - start + 1, text="getting ready")


def engine_steps(scene, rig, parts, done=None, *, text="frame"):
    """The steps that move `parts`: Damped Tracking for the parts made by that button (W-09, Part.method DAMPED),
    the Physics button's engine for the others (_physics_steps). A re-bake after Motion can hold both (hair made with
    one button, the clothes with the other): one sim with all of them comes back.

    W-09 round 2 (Kyoushvi: "Gunakan mmr setelah physics"): a Damped Tracking part with After Physics (on_physics)
    is baked by the Physics button's engine first, as that button would (Feel, Body, Objects, Limit Distance), and the
    tracking starts from that result instead of the animation (damped_track.damped_steps `base`)."""
    done = {} if done is None else done
    damped = [part for part in parts if part.method == "DAMPED"]
    if not damped:
        return (yield from _physics_steps(scene, rig, parts, done, text=text))
    from setup_wizard.kyoushvi import damped_track, pmx_physics
    onto = [part for part in damped if part.on_physics]
    base = None
    if onto:
        base = yield from _physics_steps(scene, rig, [Part(part.name, tuple(part.feel), part.start, part.end,
                                                           part.collide, limit=part.limit) for part in onto],
                                         done, text=text)
        done["physics"] = "PMX" if done.pop("engine", None) == "PMX" else "SPRING"
    sim = yield from damped_track.damped_steps(scene, rig, damped, text=text, base=base)
    if base is not None and base.parts:
        pmx_physics.merge(sim, base)   # a bone Physics moved that the tracking did not take keeps Physics's
    others = [part for part in parts if part.method != "DAMPED"]
    if others:
        physics = yield from _physics_steps(scene, rig, others, {}, text=text)
        if physics.parts:
            pmx_physics.merge(sim, physics)
    done["engine"] = "DAMPED"
    done["report"] = dict(sim.report)
    return sim


def _physics_steps(scene, rig, parts, done, *, text="frame"):
    """W-08: the spring of `parts` by the engine the panel picked (Engine: Auto, Animate Spring, PMX Physics).
    PMX physics that cannot run (no PMX file, MMD Tools off, no rigid bodies) falls back to Animate's spring and says
    why in the job's summary."""
    from setup_wizard.kyoushvi import pmx_physics
    choice = getattr(scene, "ky_spring_engine", "AUTO")
    if choice == "PMX" and not pmx_physics.available(rig):
        done["fallback"] = ("this character has no PMX file" if pmx_physics.pmx_path(rig) is None
                            else "MMD Tools is not enabled")
    elif pmx_physics.wanted(scene, rig):
        try:
            sim = yield from pmx_physics.bullet_steps(scene, rig, parts, text=text)
        except RuntimeError as error:   # no physics in the file: Animate's spring instead, and the summary says so
            done["fallback"] = str(error)
        else:
            # the chains PMX physics leaves alone (no rigid bodies, or held still by the author: Kay's tail) get
            # Animate's spring, so they still move
            baked = set(sim.sample_arrays)
            # a chain with any bone PMX physics moved is left out whole (its other bones keep their own animation)
            baked = {bone.name for part in sim.parts for chain in part.chains
                     if any(bone.name in baked for bone in chain) for bone in chain}
            # W-08 round 2 ("masih ada beberapa bagian baju yang tembus"): clothes the PMX author gave no physics stay
            # with the body as modeled, as in MMD and MMR. Animate's spring shook Yvonne's sleeves (a lone bone each) up
            # to 33 degrees a frame and put them through her forearms (3085 points inside against 629 left still).
            # Hair and tails (Kay's, held still by its author) still get Animate's spring.
            still = {bone.name for part in sim.parts if part.name == "CLOTHES" for chain in part.chains
                     if not any(spring_solver.TAIL_NAMES.search(bone.name) for bone in chain)
                     for bone in chain} - baked
            done["still"] = len(still)
            baked |= still
            rest = [Part(part.name, tuple(part.feel), part.start, part.end, part.collide, limit=part.limit)
                    for part in parts]
            spring = yield from spring_steps(scene, rig, rest, text=text, skip=baked)
            if spring.parts:
                pmx_physics.merge(sim, spring)
            done["engine"] = "PMX"
            done["report"] = dict(sim.report)
            return sim
    return (yield from spring_steps(scene, rig, parts, text=text))


# ---------------------------------------------------------------- Blender glue
def _sync_panel(context, label):
    """The panel shows the character the button works on (results.py does this before an execute())."""
    from setup_wizard.kyoushvi import activity, rig_settings
    try:
        rig_settings.sync(context.scene, getattr(context, "view_layer", None))
    except Exception as error:  # noqa: BLE001 - the button still works with the panel as it is; say so
        activity.log_exception(context, "Animate could not load the picked character's settings into the panel "
                                        "(%s); %s uses the panel as it is" % (error, label), error)


class _MotionOperator:
    bl_options = {"REGISTER", "UNDO"}

    def rig_or_cancel(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return None
        filed = physics_bones.file_unfiled(rig)   # hair the setup left in Other (NTE pinyin names)
        if any(filed.values()):
            self.report({"INFO"}, "Found %d hair and %d clothes bones by their names and put them under Hair / "
                                  "Clothes" % (filed["HAIR"], filed["CLOTHES"]))
        if not chains(rig, context.scene.ky_motion_target):
            self.report({"WARNING"}, "This character has no hair or clothes bones to move")
            return None
        return rig


_PART_WORDS = {"HAIR": "hair", "CLOTHES": "clothes"}


def _parts_text(parts):
    return " and ".join(_PART_WORDS[part] for part in parts)


class KYOUSHVI_OT_AddSway(_MotionOperator, Operator):
    bl_idname = "kyoushvi.add_sway"
    bl_label = "Make Breeze"   # U-04 / D-4: hair Sway is shown as Breeze (the dance style Sway is Lean)
    bl_description = (
        "Make the hair or clothes move gently, as in a light breeze. It plays live, costs almost "
        "no speed and needs no baking. Best for poses where the body is still. On hair or clothes with a baked "
        "spring, the breeze is added on top of the spring"
    )

    clear_spring: bpy.props.BoolProperty(
        name="Clear Spring", default=False, options={"SKIP_SAVE"},
        description="Delete the baked spring of these bones first, so they only move with the breeze")

    def execute(self, context):
        rig = self.rig_or_cancel(context)
        if rig is None:
            return {"CANCELLED"}
        scene = context.scene
        sprung = sprung_parts(rig, scene.ky_motion_target)
        cleared = 0
        if sprung and self.clear_spring:
            from setup_wizard.kyoushvi import results
            for part in sprung:
                cleared += clear_spring(rig, part)
            results.forget(rig, results.SPRING, sprung)
        _switch_on(scene, scene.ky_motion_target)
        count = add_sway(rig, scene.ky_motion_target, scene.ky_sway_strength, scene.ky_sway_speed, scene)
        if sprung and self.clear_spring:
            self.report({"INFO"}, "Breeze added to %d bones; the baked spring of the %s was cleared (%d keys)" % (
                count, _parts_text(sprung), cleared))
        elif sprung:
            self.report({"INFO"}, "Breeze added to %d bones, on top of the spring of the %s" % (
                count, _parts_text(sprung)))
        else:
            self.report({"INFO"}, "Breeze added to %d bones" % count)
        return {"FINISHED"}


class KYOUSHVI_OT_RemoveSway(_MotionOperator, Operator):
    bl_idname = "kyoushvi.remove_sway"
    bl_label = "Clear Breeze"
    bl_description = "Remove the breeze and put the hair or clothes back to how they were"

    def execute(self, context):
        rig = self.rig_or_cancel(context)
        if rig is None:
            return {"CANCELLED"}
        self.report({"INFO"}, "Breeze removed from %d bones" % remove_sway(rig, context.scene.ky_motion_target,
                                                                        context.scene))
        return {"FINISHED"}


class KYOUSHVI_OT_BakeSpring(character.RigOperator, _MotionOperator, Operator):
    bl_idname = "kyoushvi.bake_spring"
    bl_label = "Make Spring"
    bl_description = (
        "Make the hair or clothes follow the body's movement: they lag behind, then catch up. "
        "Baked over the scene's frame range (or the preview range while it is on) into a layer of its own, on top "
        "of any keys you set on the hair yourself (they stay as they are). The status bar shows how far it got; Esc "
        "stops it and changes nothing. Animate the body first, and click again after you change it"
    )
    bl_options = {"REGISTER"}   # the job pushes its own undo step when it is done

    def invoke(self, context, _event):
        _sync_panel(context, self.bl_label)   # results.py does this for execute(), which a click does not call
        return self._make(context)

    @character.transaction
    def _make(self, context):
        return self._start(context, modal=None, record=True)

    @registry.after_make(registry.SPRING)
    @character.transaction
    def execute(self, context):
        return self._start(context, modal=False, record=False)   # results.py notes it after execute()

    def _start(self, context, modal, record):
        rig = self.rig_or_cancel(context)
        if rig is None:
            return {"CANCELLED"}
        job = make_spring_job(context, rig, context.scene.ky_motion_target, record=record)
        return jobs.start(context, job, operator=self, modal=modal)


class KYOUSHVI_OT_ClearSpring(character.RigOperator, _MotionOperator, Operator):
    bl_idname = "kyoushvi.clear_spring"
    bl_label = "Clear Spring"
    bl_description = ("Remove what Make Spring baked on the hair or clothes. Keys you set on them yourself stay "
                      "as they are, and the hair or clothes go back to how they were")

    @registry.after_clear(registry.SPRING)
    @character.transaction
    def execute(self, context):
        rig = self.rig_or_cancel(context)
        if rig is None:
            return {"CANCELLED"}
        removed = clear_spring(rig, context.scene.ky_motion_target)
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "%d spring keyframes removed" % removed)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_AddSway, KYOUSHVI_OT_RemoveSway, KYOUSHVI_OT_BakeSpring, KYOUSHVI_OT_ClearSpring)
_SCENE_PROPERTIES = {
    "ky_motion_target": bpy.props.EnumProperty(
        name="Apply To", default="BOTH", description="Which parts of the character move",
        items=[("HAIR", "Hair", "Hair bones only"), ("CLOTHES", "Clothes", "Clothes bones only"),
               ("BOTH", "Both", "Hair and clothes")]),
    "ky_sway_strength": bpy.props.FloatProperty(
        name="Strength", default=1.0, min=0.0, max=4.0, update=_sway_slider_changed,
        description="How far the breeze swings. Changes a breeze already made right away"),
    "ky_sway_speed": bpy.props.FloatProperty(
        name="Speed", default=1.0, min=0.1, max=4.0, update=_sway_slider_changed,
        description="How fast the breeze swings. Changes a breeze already made right away"),
    "ky_spring_preset": bpy.props.EnumProperty(   # the clothes' Feel (before B-24 it was the hair's too)
        name="Cloth Feel", default="HAIR", description="How the clothes react to movement",
        items=PRESET_ITEMS),
    "ky_spring_preset_hair": bpy.props.EnumProperty(
        name="Hair Feel", default="CALM", description="How the hair reacts to movement",
        items=PRESET_ITEMS),
    "ky_spring_engine": bpy.props.EnumProperty(   # W-08 (W-09: the Physics button's engine)
        name="Engine", default="AUTO", items=[(key, label, text) for key, label, text in (
            ("AUTO", "Auto", "PMX Physics when the character came from a PMX file with physics, else Animate Spring"),
            ("ANIMATE", "Animate Spring", "Animate's own spring on the hair and clothes bones"),
            ("PMX", "PMX Physics", "The rigid bodies and joints the PMX author made, simulated in Bullet (as "
                                   "MikuMikuRig's Assign Physics), then baked like the spring"))],
        description="What moves the hair and clothes when you click Physics"),
    "ky_spring_collide": bpy.props.BoolProperty(
        name="Collide with Body", default=True,
        description="While baking with Physics, keep the hair and clothes from passing through the body, arms and "
                    "legs. Damped Tracking does not collide"),
    "ky_spring_limit": bpy.props.BoolProperty(   # W-09
        name="Limit Distance", default=True,
        description="Keep the hair from swinging into the face (with Animate Spring also into the body where it rests "
                    "close), like a Limit Distance constraint measured for you. Used by Physics and Damped Tracking. "
                    "With Body off, only this keeps the hair out: lighter, but it may swing through the shoulders"),
    "ky_spring_softness": bpy.props.FloatProperty(   # W-09
        name="Tracking Softness", default=SOFTNESS, min=0.0, max=1.0, subtype="FACTOR",
        description="Damped Tracking only: how far each hair and clothes bone lags behind the movement, like the "
                    "influence of MikuMikuRig's damped tracking. 0 follows the animation exactly, higher is softer and "
                    "slower. 0.4 suits most hair"),
    "ky_spring_after_physics": bpy.props.BoolProperty(   # W-09 round 2 (Kyoushvi: "Gunakan mmr setelah physics")
        name="After Physics", default=True,
        description="Damped Tracking button: bake the hair and clothes with Physics first (Engine, Feel, Body, "
                    "Objects), then add the damped tracking on top of that, so they keep out of the body and still "
                    "lag softly. Off: damped tracking alone, on the animation, with no physics"),
    "ky_spring_method": bpy.props.EnumProperty(   # W-09: set by the two buttons, kept per character
        name="Hair & Cloth Method", default="PHYSICS",
        items=[("PHYSICS", "Physics", "Made with the Physics button (Animate Spring or PMX Physics)"),
               ("DAMPED", "Damped Tracking", "Made with the Damped Tracking button (no physics)")],
        description="Which button made the hair and clothes of this character: Physics or Damped Tracking"),
    "ky_spring_collide_scene": bpy.props.BoolProperty(   # R8
        name="Collide with Objects", default=True,
        description="While baking, keep the hair and clothes out of the other objects they touch: the car, chair or "
                    "bench the character sits on, a table, the floor. Objects that move or bend during the shot are "
                    "left out"),
    "ky_motion_hair_on": bpy.props.BoolProperty(
        name="Hair Moves", default=True, update=_update_toggles,
        description="Switch all hair motion on or off (breeze, baked spring and the setup's follow-through). "
                    "Off puts the hair back in its rest shape; nothing is deleted"),
    "ky_motion_clothes_on": bpy.props.BoolProperty(
        name="Clothes Move", default=True, update=_update_toggles,
        description="Switch all clothes motion on or off (breeze, baked spring and the setup's follow-through). "
                    "Off puts the clothes back in their rest shape; nothing is deleted"),
}


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
