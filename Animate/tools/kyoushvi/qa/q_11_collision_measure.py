# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-11 collision v2: the numbers its acceptance check is made of (ROADMAP-10 Q-11; audit SECONDARY-02, -07, -13,
PERF-V2). Runs inside Blender on a synthetic character built here, through sway_spring.bake_spring (the same solver
and colliders Make Spring uses), so the same code measures the add-on before Q-11 and after it.

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_11_collision_measure.py \\
        -- --out q11.json

The character: a spine, a head with a round face (a sphere skinned to the head), a two-curve bust (two spheres, each
skinned to its DEF-breast bone, which bounce), a chest and waist (a cylinder), two thighs (cylinders on the thigh
bones). Hair: three bangs lying on the face, two side locks hanging over the inner edge of the bust. Clothes: a skirt of
eight chains in a ring around the hips. Every body part is a simple shape, so how deep a strand's mesh goes into it is
measured exactly: the strands' meshes are ribbons skinned by hand (vertex = pose matrix @ rest inverse @ rest
position), the bodies are spheres and capsules moved by their bones (CLAUDE.md: evaluated meshes are not used).

Scenarios
    dance  the chest sways and bobs, the head nods and turns, the breasts bounce (3 cm, twice a second, the size of
           a Chest Strength 3 peak), the legs swing: per contact bone the jitter ratio of its tip (metrics.jitter_ratio
           against its path without the spring), the deepest ribbon vertex inside the face, the bust and the thighs,
           and the skirt's neighbour spacing against rest
    walk   the same without the head and chest moves: the legs swing as in a walk (skirt spacing, thighs)
    reference  the dance baked again with the face and torso shells looked up by ray casts (the path before PERF-V2,
           kept as the reference): the largest tip gap, and the simulation cost of both
"""
import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT, ROOT / "tools" / "kyoushvi"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from qa import invariants, metrics  # noqa: E402

FPS = 30
SECONDS = 4.0
HEAD_CENTRE, HEAD_RADIUS = Vector((0.0, 0.0, 1.62)), 0.09
BREAST_RADIUS = 0.065
BREASTS = {"L": Vector((0.075, -0.07, 1.31)), "R": Vector((-0.075, -0.07, 1.31))}
TORSO_RADIUS = 0.11          # the chest and waist cylinder around the spine (z 1.0 to 1.42)
THIGH_RADIUS = 0.065
THIGH_TOP, THIGH_BOTTOM = 0.93, 0.50
RIBBON_HALF = 0.006          # half the width of a strand's mesh
SKIRT_CHAINS, SKIRT_BONES, SKIRT_RADIUS = 8, 3, 0.165   # 1 cm outside the thighs at rest
CONTACT = 0.012              # a bone whose tip comes this close to a body surface (no spring) is a contact bone


def _sphere_mesh(name, centre, radius, rig, group, material=None):
    mesh = bpy.data.meshes.new(name)
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=32, v_segments=16, radius=radius, matrix=Matrix.Translation(centre))
    shape.to_mesh(mesh)
    shape.free()
    return _skinned(name, mesh, rig, group, material)


def _cylinder_mesh(name, bottom, top, radius, rig, group):
    mesh = bpy.data.meshes.new(name)
    shape = bmesh.new()
    length = (top - bottom).length
    axis = (top - bottom).normalized()
    turn = Vector((0.0, 0.0, 1.0)).rotation_difference(axis).to_matrix().to_4x4()
    bmesh.ops.create_cone(shape, cap_ends=True, segments=32, radius1=radius, radius2=radius, depth=length,
                          matrix=Matrix.Translation((bottom + top) / 2.0) @ turn)
    bmesh.ops.subdivide_edges(shape, edges=[e for e in shape.edges if abs((e.verts[0].co - e.verts[1].co).dot(axis))
                                            > 0.5 * length], cuts=12)
    shape.to_mesh(mesh)
    shape.free()
    return _skinned(name, mesh, rig, group, None)


def _skinned(name, mesh, rig, group, material):
    if material:
        mesh.materials.append(bpy.data.materials.new(material))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    obj.vertex_groups.new(name=group).add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    return obj


def _bone(edit, name, head, tail, parent=None, connect=False):
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
    bone.use_connect = connect
    return bone


def _arc(centre, radius, x, angles):
    """Points on the front of a sphere at height angles (degrees above the horizontal front), shifted x sideways."""
    out = []
    for angle in angles:
        a = math.radians(angle)
        out.append(centre + Vector((x, -math.cos(a) * radius, math.sin(a) * radius)))
    return out


def build(work):
    """<work>/q11.blend: the character above, at FPS, no keys. Returns the path."""
    path = Path(work) / "q11.blend"
    if path.exists():
        return path
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.frame_start, scene.frame_end = 1, int(SECONDS * FPS)
    rig = bpy.data.objects.new("Q11", bpy.data.armatures.new("Q11"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    _bone(edit, "DEF-spine", (0, 0, 0.93), (0, 0, 1.05))
    _bone(edit, "DEF-spine.001", (0, 0, 1.05), (0, 0, 1.15), "DEF-spine", True)
    _bone(edit, "DEF-spine.002", (0, 0, 1.15), (0, 0, 1.25), "DEF-spine.001", True)
    _bone(edit, "DEF-spine.003", (0, 0, 1.25), (0, 0, 1.42), "DEF-spine.002", True)
    _bone(edit, "DEF-spine.004", (0, 0, 1.42), (0, 0, 1.52), "DEF-spine.003", True)
    _bone(edit, "DEF-spine.006", (0, 0, 1.52), (0, 0, 1.75), "DEF-spine.004", True)
    for side, sign in (("L", 1.0), ("R", -1.0)):
        centre = BREASTS[side]
        _bone(edit, "DEF-breast." + side, centre + Vector((0, 0.04, 0)), centre + Vector((0, -0.02, 0)),
              "DEF-spine.003")
        _bone(edit, "DEF-thigh." + side, (0.09 * sign, 0, THIGH_TOP), (0.09 * sign, 0, THIGH_BOTTOM), "DEF-spine")
    hair, clothes = [], []
    for index, x in enumerate((-0.03, 0.0, 0.03)):   # bangs on the face: 2.5 cm bones 6 mm off the skin
        points = _arc(HEAD_CENTRE, HEAD_RADIUS + 0.006, x, (55, 38, 21, 4))
        previous = "DEF-spine.006"
        for number in range(3):
            name = "bang%d.%d" % (index, number)
            _bone(edit, name, points[number], points[number + 1], previous, number > 0)
            hair.append(name)
            previous = name
    for side, sign in (("L", 1.0), ("R", -1.0)):   # side locks over the inner edge of each breast
        previous = "DEF-spine.006"
        top = Vector((0.03 * sign, -0.125, 1.47))   # 6 mm in front of the breast's inner edge
        for number in range(4):
            name = "lock.%s.%d" % (side, number)
            _bone(edit, name, top - Vector((0, 0, 0.045 * number)), top - Vector((0, 0, 0.045 * (number + 1))),
                  previous, number > 0)
            hair.append(name)
            previous = name
    for chain in range(SKIRT_CHAINS):   # the skirt: a ring of chains around the hips, a little away from the thighs
        angle = 2.0 * math.pi * chain / SKIRT_CHAINS
        out = Vector((math.cos(angle), math.sin(angle), 0.0))
        previous = "DEF-spine"
        start = Vector((0.0, 0.0, 0.95)) + out * SKIRT_RADIUS
        for number in range(SKIRT_BONES):
            head = start + out * 0.01 * number - Vector((0, 0, 0.075 * number))
            tail = start + out * 0.01 * (number + 1) - Vector((0, 0, 0.075 * (number + 1)))
            name = "skirt%d.%d" % (chain, number)
            _bone(edit, name, head, tail, previous, number > 0)
            clothes.append(name)
            previous = name
    bpy.ops.object.mode_set(mode="OBJECT")
    for names, label in ((hair, "Hair"), (clothes, "Clothes")):
        collection = rig.data.collections.new(label)
        for name in names:
            collection.assign(rig.data.bones[name])
    _sphere_mesh("Face", HEAD_CENTRE, HEAD_RADIUS, rig, "DEF-spine.006", material="Face")
    for side in ("L", "R"):
        _sphere_mesh("Breast." + side, BREASTS[side], BREAST_RADIUS, rig, "DEF-breast." + side)
        sign = 1.0 if side == "L" else -1.0
        _cylinder_mesh("Thigh." + side, Vector((0.09 * sign, 0, THIGH_BOTTOM)), Vector((0.09 * sign, 0, THIGH_TOP)),
                       THIGH_RADIUS, rig, "DEF-thigh." + side)
    _cylinder_mesh("Torso", Vector((0, 0, 1.25)), Vector((0, 0, 1.42)), TORSO_RADIUS, rig, "DEF-spine.003")
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


def _key(rig, name, prop, frames, values):
    bone = rig.pose.bones[name]
    for frame, value in zip(frames, values):
        setattr(bone, prop, value)
        bone.keyframe_insert(prop, frame=frame)


def _q(axis, degrees):
    from mathutils import Quaternion
    return Quaternion(axis, math.radians(degrees))


def animate(rig, scene, dance=True):
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    seconds = [(f - scene.frame_start) / FPS for f in frames]
    swing = [math.sin(2 * math.pi * t) for t in seconds]               # the legs: one step a second each
    _key(rig, "DEF-thigh.L", "rotation_quaternion", frames, [_q((1, 0, 0), 32 * s) for s in swing])
    _key(rig, "DEF-thigh.R", "rotation_quaternion", frames, [_q((1, 0, 0), -32 * s) for s in swing])
    # the hips as in a walk: they turn with the legs, sway sideways and bob twice a step
    _key(rig, "DEF-spine", "rotation_quaternion", frames,
         [_q((0, 0, 1), 8 * s) @ _q((0, 1, 0), 4 * math.cos(2 * math.pi * t)) for s, t in zip(swing, seconds)])
    _key(rig, "DEF-spine", "location", frames,
         [Vector((0.03 * math.sin(2 * math.pi * t), 0.0, 0.02 * math.cos(4 * math.pi * t))) for t in seconds])
    if not dance:
        return
    _key(rig, "DEF-spine.001", "rotation_quaternion", frames,
         [_q((0, 1, 0), 9 * math.sin(2 * math.pi * t)) @ _q((1, 0, 0), 6 * math.sin(2 * math.pi * 2 * t))
          for t in seconds])
    _key(rig, "DEF-spine.004", "rotation_quaternion", frames,
         [_q((0, 0, 1), 20 * math.sin(2 * math.pi * 0.75 * t)) @ _q((1, 0, 0), 12 * math.sin(2 * math.pi * 1.5 * t))
          for t in seconds])
    for side in ("L", "R"):   # the bounce: up 3 cm and a little forward twice a second (a Chest Strength 3 peak)
        bob = [0.5 - 0.5 * math.cos(2 * math.pi * 2 * t) for t in seconds]
        _key(rig, "DEF-breast." + side, "location", frames, [Vector((0.0, -0.01 * b, 0.03 * b)) for b in bob])


def _strands(rig):
    return [b.name for b in rig.pose.bones if b.name.startswith(("bang", "lock.", "skirt"))]


def _ribbon(rig, name):
    """Rest positions (armature space) of the strand bone's mesh: the edges and middle of a 12 mm ribbon along it."""
    bone = rig.data.bones[name]
    side = bone.matrix_local.to_3x3() @ Vector((RIBBON_HALF, 0.0, 0.0))
    points = []
    for share in (0.0, 0.25, 0.5, 0.75, 1.0):
        centre = bone.head_local.lerp(bone.tail_local, share)
        points += [centre - side, centre, centre + side]
    return points


def _bodies(rig):
    """Analytic body parts as posed now: [(kind, part, centre or (a, b), radius)] in world space."""
    world = rig.matrix_world
    pose = rig.pose.bones

    def moved(name, point):
        return world @ (pose[name].matrix @ (rig.data.bones[name].matrix_local.inverted() @ point))

    out = [("sphere", "face", moved("DEF-spine.006", HEAD_CENTRE), HEAD_RADIUS)]
    for side in ("L", "R"):
        out.append(("sphere", "bust", moved("DEF-breast." + side, BREASTS[side]), BREAST_RADIUS))
        sign = 1.0 if side == "L" else -1.0
        out.append(("capsule", "thighs", (moved("DEF-thigh." + side, Vector((0.09 * sign, 0, THIGH_TOP))),
                                          moved("DEF-thigh." + side, Vector((0.09 * sign, 0, THIGH_BOTTOM)))),
                    THIGH_RADIUS))
    out.append(("capsule", "torso", (moved("DEF-spine.003", Vector((0, 0, 1.25))),
                                     moved("DEF-spine.003", Vector((0, 0, 1.42)))), TORSO_RADIUS))
    return out


def _depth(point, body):
    """How far `point` is inside the body part (negative: outside)."""
    kind, _part, where, radius = body
    if kind == "sphere":
        return radius - (point - where).length
    a, b = where
    ab = b - a
    t = min(max((point - a).dot(ab) / max(ab.length_squared, 1e-12), 0.0), 1.0)
    return radius - (point - (a + ab * t)).length


def sample(scene, rig):
    """Per frame: {bone: tip (world)}, {bone: [ribbon vertices (world)]}, bodies."""
    names = _strands(rig)
    rest = {name: _ribbon(rig, name) for name in names}
    inverse = {name: rig.data.bones[name].matrix_local.inverted() for name in names}
    rows = []
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        world = rig.matrix_world
        tips, ribbons = {}, {}
        for name in names:
            matrix = world @ rig.pose.bones[name].matrix @ inverse[name]
            ribbons[name] = [matrix @ p for p in rest[name]]
            tips[name] = (world @ rig.pose.bones[name].tail).copy()
        rows.append((tips, ribbons, _bodies(rig)))
    return rows


def _hide(rig):
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True


def _show(rig):
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            obj.hide_viewport = False


def bake(scene, rig):
    from setup_wizard.kyoushvi import sway_spring
    _show(rig)
    started = time.perf_counter()
    captured = {}
    real = sway_spring.Spring.finish

    def finish(self):
        captured.setdefault("sims", []).append(self)
        return real(self)

    sway_spring.Spring.finish = finish
    try:
        for part in ("HAIR", "CLOTHES"):   # each with the Feel Make Spring gives it by default (Calm, Hair)
            sway_spring.bake_spring(rig, scene, part, scene.frame_start, scene.frame_end,
                                    *sway_spring.PRESETS[sway_spring.preset_for(scene, part)], collide=True)
    finally:
        sway_spring.Spring.finish = real
    seconds = time.perf_counter() - started
    _hide(rig)
    return seconds, captured.get("sims", [])


def _penetration(rows, parts, names):
    worst = {part: 0.0 for part in parts}
    for _tips, ribbons, bodies in rows:
        for body in bodies:
            if body[1] not in parts:
                continue
            for name in names:
                for point in ribbons[name]:
                    worst[body[1]] = max(worst[body[1]], _depth(point, body))
    return worst


def _contact_bones(rigid, names):
    out = []
    for name in names:
        near = min(-_depth(tips[name], body) for tips, _r, bodies in rigid for body in bodies)
        if near < CONTACT:
            out.append(name)
    return out


def _spacing(rows, rest_rows):
    """Largest share by which neighbouring skirt joints (same depth, next chain) move closer or apart than at rest."""
    worst = 0.0
    tips0 = rest_rows[0][0]
    for tips, _ribbons, _bodies in rows:
        for number in range(SKIRT_BONES):
            for chain in range(SKIRT_CHAINS):
                a = "skirt%d.%d" % (chain, number)
                b = "skirt%d.%d" % ((chain + 1) % SKIRT_CHAINS, number)
                rest = (tips0[a] - tips0[b]).length
                worst = max(worst, abs((tips[a] - tips[b]).length / rest - 1.0))
    return worst


def scenario(work, dance=True, reference=False):
    path = build(work)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    invariants.enable_addon()
    scene = bpy.context.scene
    rig = bpy.data.objects["Q11"]
    still = sample(scene, rig)   # the rest pose, for the skirt's spacing at rest
    animate(rig, scene, dance)
    _hide(rig)
    rigid = sample(scene, rig)
    from setup_wizard.kyoushvi import sway_spring
    real_map = getattr(sway_spring, "_depth_map", None)
    if reference:
        if real_map is None:
            return {"error": "no depth map in this add-on: the ray casts are its only path"}
        sway_spring._depth_map = _ray_cast_map
    try:
        seconds, sims = bake(scene, rig)
    finally:
        if real_map is not None:
            sway_spring._depth_map = real_map
    sprung = sample(scene, rig)
    names = _strands(rig)
    hair = [n for n in names if not n.startswith("skirt")]
    skirt = [n for n in names if n.startswith("skirt")]
    contacts = _contact_bones(rigid, names)
    ratios = {}
    for name in contacts:
        moved = [tuple(r[0][name]) for r in sprung]
        base = [tuple(r[0][name]) for r in rigid]
        deviation = [Vector(a) - Vector(b) for a, b in zip(moved, base)]
        steps = [(b - a).length for a, b in zip(deviation, deviation[1:])]
        if max(steps) < 1e-4:   # a bone the spring barely moves (0.1 mm/frame): its ratio would be rounding noise
            continue
        ratios[name] = metrics.jitter_ratio(moved, base)
    out = {"frames": len(sprung), "contact_bones": len(contacts),
           "jitter": {k: round(v, 3) for k, v in sorted(ratios.items())},
           "jitter_under_0_85": sum(1 for v in ratios.values() if v < 0.85) / max(len(ratios), 1),
           "hair_inside_mm": {k: v * 1000.0 for k, v in _penetration(sprung, ("face", "bust", "torso"), hair).items()},
           "skirt_inside_mm": {k: v * 1000.0 for k, v in _penetration(sprung, ("thighs",), skirt).items()},
           "rigid_hair_inside_mm": {k: v * 1000.0 for k, v in
                                    _penetration(rigid, ("face", "bust", "torso"), hair).items()},
           "rigid_skirt_inside_mm": {k: v * 1000.0 for k, v in _penetration(rigid, ("thighs",), skirt).items()},
           "skirt_spacing_share": _spacing(sprung, still),
           "rigid_skirt_spacing_share": _spacing(rigid, still),
           "bake_seconds": seconds,
           "solver_ms_per_frame": sum(sim.ms_per_frame for sim in sims),
           "tips": {name: [tuple(r[0][name]) for r in sprung] for name in names}}
    return out


class _RayCastMap:
    """The face and torso shells looked up by ray casts per point (HeadShell.surface, the path before PERF-V2)."""

    def __init__(self, shell):
        import numpy as np
        self.shell = shell
        self.centre = np.array(tuple(shell.centre))
        self.reach = shell.reach

    def near(self, points, _keep, _margin):
        import numpy as np
        return np.ones(len(points), dtype=bool)   # the reference tests every point on every step

    def push(self, points, keep, clearance=False):
        import numpy as np
        points = np.asarray(points, dtype=float)
        move = np.zeros_like(points)
        gap = np.full(len(points), np.nan)
        for index, point in enumerate(points):
            p = Vector(point.tolist())
            surface = self.shell.surface(p)
            if surface is None:
                continue
            offset = p - self.shell.centre
            gap[index] = offset.length - surface
            if gap[index] < keep[index]:
                move[index] = tuple(self.shell.centre + offset.normalized() * (surface + keep[index]) - p)
        return (move, gap) if clearance else move


def _ray_cast_map(shell):
    found = getattr(shell, "depth", None)
    if not isinstance(found, _RayCastMap):
        found = shell.depth = _RayCastMap(shell)
    return found


def measure_all(work):
    out = {"dance": scenario(work, dance=True), "walk": scenario(work, dance=False),
           "reference": scenario(work, dance=True, reference=True)}
    dance, ref = out["dance"], out["reference"]
    if "error" not in ref:
        gaps = {name: max((Vector(a) - Vector(b)).length for a, b in zip(path, ref["tips"][name])) * 1000.0
                for name, path in dance["tips"].items()}
        out["reference_tip_gap_mm"] = max(gaps.values())
        out["reference_gap_by_bone_mm"] = dict(sorted(gaps.items(), key=lambda item: -item[1])[:5])
        out["reference_under_2mm_share"] = sum(1 for v in gaps.values() if v <= 2.0) / len(gaps)
    for key in ("dance", "walk", "reference"):
        out[key].pop("tips", None)
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="q_11_collision_measure")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    invariants.enable_addon()
    numbers = measure_all(tempfile.mkdtemp(prefix="q11_"))
    text = json.dumps(numbers, indent=1, sort_keys=True, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print("Q11 NUMBERS " + json.dumps(numbers, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
