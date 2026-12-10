# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-04/W-05 measurements: hair, tail, straps and sleeve cloth during a walk (Kyoushvi, 2-3 Dec 2026, Kay).

prepare(path) opens a set-up character (never saved), makes the walk Kyoushvi made (Casual Female, Forward, 60 fps)
and Make Hair & Cloth with his Feel (Floaty for hair and clothes, Collide Body + Objects). measure(rig, start, end)
then reads every frame:
- inside: points of the swinging meshes (vertices weighted most to a Hair/Clothes chain bone) more than 1 cm inside
  the body skin (polygons whose vertices are weighted most to a body DEF bone), per chain kind and body region;
- swing: each chain bone's turn away from its rest pose (degrees), the largest per kind;
- flicker: the chain tip's change of direction between two frames, in degrees per 1/60 s (p99 and max per kind).
Only the armature deforms the meshes while measuring (outlines and other modifiers are switched off; nothing is saved).
"""
import math
import os
import re
import sys

import bpy
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from qa import invariants  # noqa: E402

BODY = re.compile(r"^DEF-(spine|neck|head|chest|upper_arm|forearm|hand|thigh|shin|pelvis|hips|breast|shoulder)")
INSIDE = 0.01          # metres
SEARCH = 0.08          # metres: a point further from the skin than this is outside for sure
MAX_POINTS = 5000      # per kind, spread evenly
OVER_LIMIT = 52.0      # degrees: the solver keeps a bone within 50 of its animated direction (2 for rounding)


def kind_of(chain, part):
    names = " ".join(bone.name for bone in chain).lower()
    if "尾" in names or "tail" in names:
        return "tail"
    if "袖" in names or "sleeve" in names or "cuff" in names:
        return "sleeve"
    if part == "HAIR":
        return "hair"
    if "skirt" in names or "スカート" in names or "裙" in names:
        return "skirt"
    return "cloth"


def chain_kinds(rig):
    from setup_wizard.kyoushvi import sway_spring
    kinds, seen = {}, set()
    for part in ("HAIR", "CLOTHES"):
        for chain in sway_spring.chains(rig, part, exclude=seen):
            kinds[tuple(bone.name for bone in chain)] = kind_of(chain, part)
            seen.update(bone.name for bone in chain)
    return kinds


def prepare(path, fps=60, cycles=3, feel="SOFT"):
    """Open `path` (never saved), make Walk Casual Female Forward and Make Hair & Cloth. Returns (rig, start, end)."""
    from setup_wizard.kyoushvi import character, results
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    rig = next(obj for obj in scene.objects if obj.type == "ARMATURE" and obj.get("gacha_game"))
    character.pick(bpy.context, rig)
    scene.ky_chest_bounce = False
    scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = "CASUAL", "FEMALE", "FORWARD"
    scene.ky_walk_cycles = cycles
    scene.frame_set(scene.frame_start)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError("Make Walk: %s" % text)
    start, end = results.frame_range(rig, "walk")
    scene.frame_start, scene.frame_end = int(start), int(end)
    scene.ky_spring_preset = scene.ky_spring_preset_hair = feel
    scene.ky_spring_collide = True
    scene.ky_spring_collide_scene = True
    scene.ky_motion_target = "BOTH"
    ok, text = invariants.press("kyoushvi.make_hair_cloth")
    if not ok:
        raise RuntimeError("Make Hair & Cloth: %s" % text)
    return rig, int(start), int(end)


def _meshes(rig):
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.visible_get()
            and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)]


def _dominant(obj, rig):
    """[bone name or None] per vertex: the bone it is weighted most to. Only bone groups compete: a PMX mesh carries
    'mmd_edge_scale' (outline width, weight 1 everywhere), which would win every vertex."""
    bones = rig.data.bones
    names = {group.index: group.name for group in obj.vertex_groups if group.name in bones}
    out = []
    for vertex in obj.data.vertices:
        best, weight = None, 0.0
        for element in vertex.groups:
            if element.weight > weight and element.group in names:
                best, weight = element.group, element.weight
        out.append(names.get(best))
    return out


class Reader:
    """Which vertices are body skin and which swing (per kind), read once in rest."""

    def __init__(self, rig, kinds):
        self.rig = rig
        bone_kind = {name: kind for chain, kind in kinds.items() for name in chain}
        self.chains = kinds
        self.meshes = []
        self.weighted = set()   # chain bones that move some vertex most (PMX end bones such as 錘 move none)
        for obj in _meshes(rig):
            owner = _dominant(obj, rig)
            self.weighted.update(name for name in owner if name in bone_kind)
            body = [i for i, name in enumerate(owner) if name and BODY.match(name)]
            swing = {}
            for i, name in enumerate(owner):
                kind = bone_kind.get(name)
                if kind:
                    swing.setdefault(kind, []).append(i)
            body_set = set(body)
            polys, owners = [], []
            for p in obj.data.polygons:
                if all(v in body_set for v in p.vertices):
                    polys.append(tuple(p.vertices))
                    owners.append(_region(owner[p.vertices[0]]))
            if not polys and not swing:
                continue
            for modifier in obj.modifiers:
                if modifier.type != "ARMATURE":
                    modifier.show_viewport = False
            self.meshes.append((obj, polys, swing, len(obj.data.vertices), not swing, owners))   # no swing: bare skin
        counts = {}
        for _obj, _polys, swing, _n, _skin, _owners in self.meshes:
            for kind, idx in swing.items():
                counts[kind] = counts.get(kind, 0) + len(idx)
        self.step = {kind: max(1, count // MAX_POINTS) for kind, count in counts.items()}

    def frame(self):
        graph = bpy.context.evaluated_depsgraph_get()
        verts, faces, skin, points = [], [], [], {}
        self.face_region, self.skin_region = [], []
        for obj, polys, swing, count, bare, owners in self.meshes:
            mesh = obj.evaluated_get(graph).data
            if len(mesh.vertices) != count:
                continue
            co = [0.0] * (count * 3)
            mesh.vertices.foreach_get("co", co)
            matrix = obj.matrix_world
            world = [matrix @ _v(co, i) for i in range(count)]
            base = len(verts)
            verts.extend(world)
            faces.extend(tuple(base + v for v in poly) for poly in polys)
            self.face_region.extend(owners)
            if bare:
                skin.extend(tuple(base + v for v in poly) for poly in polys)
                self.skin_region.extend(owners)
            for kind, idx in swing.items():
                points.setdefault(kind, []).extend(world[i] for i in idx[::self.step[kind]])
        return verts, faces, skin, points


def _v(co, i):
    from mathutils import Vector
    return Vector((co[3 * i], co[3 * i + 1], co[3 * i + 2]))


def _region(bone_name):
    """'DEF-upper_arm.L.001' -> 'upper_arm'"""
    match = BODY.match(bone_name or "")
    return match.group(1) if match else "?"


def _inside(tree, points):
    """{point index: face index} of the points more than INSIDE behind the nearest surface."""
    if tree is None:
        return {}
    out = {}
    for index, point in enumerate(points):
        loc, normal, face, dist = tree.find_nearest(point, SEARCH)
        if loc is not None and dist > INSIDE and (point - loc).dot(normal) < 0.0:
            out[index] = (face, dist)
    return out


def _directions(rig, names):
    world = rig.matrix_world.to_3x3()
    bones = rig.pose.bones
    return {name: (world @ (bones[name].tail - bones[name].head)).normalized() for name in names}


def _rest(bone):
    bone.location = (0.0, 0.0, 0.0)
    bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    bone.rotation_euler = (0.0, 0.0, 0.0)
    bone.scale = (1.0, 1.0, 1.0)


def _spring_track(rig):
    data = rig.animation_data
    return next((t for t in data.nla_tracks if t.name == "Animate Spring"), None) if data else None


def measure(rig, start, end, step=1):
    """{kind: {"inside_max", "inside_mean", "swing_max", "flicker_p99", "flicker_max"}} over frames start..end."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    kinds = chain_kinds(rig)
    reader = Reader(rig, kinds)
    stats = {kind: {"inside": [], "skin": [], "new": [], "new_skin": [], "regions": {}, "swing": 0.0, "flicker": [],
                   "over": 0, "bone_frames": 0}
             for kind in set(kinds.values())}
    at_rest = {}   # (kind, tree) -> point indices inside on the first frame (hair roots in the scalp and the like)
    last_tip = {}
    for frame in range(start, end + 1, step):
        scene.frame_set(frame)
        verts, faces, skin, points = reader.frame()
        trees = {"inside": BVHTree.FromPolygons(verts, faces) if faces else None,
                 "skin": BVHTree.FromPolygons(verts, skin) if skin else None}
        for kind, pts in points.items():
            for key, tree in trees.items():
                found = _inside(tree, pts)
                stats[kind][key].append(len(found))
                rest = at_rest.setdefault((kind, key), set(found))
                new = {i: f for i, f in found.items() if i not in rest}
                stats[kind]["new" if key == "inside" else "new_skin"].append(len(new))
                regions = reader.face_region if key == "inside" else reader.skin_region
                for face, depth in new.values():
                    stats[kind].setdefault("depths", []).append(depth)
                    name = key + ":" + regions[face]
                    stats[kind]["regions"][name] = stats[kind]["regions"].get(name, 0) + 1
        # swing: how far the spring pulls each bone from where the motion alone puts it (the solver's limit is 50
        # degrees around that direction); read with the spring layer on, then muted
        names = [name for chain in kinds for name in chain]
        sprung = _directions(rig, names)
        track = _spring_track(rig)
        if track is not None:
            # a muted layer leaves its bones at their last value (nothing else keys them): put them in rest first
            track.mute = True
            for name in names:
                _rest(rig.pose.bones[name])
            scene.frame_set(frame)
            plain = _directions(rig, names)
            track.mute = False
            scene.frame_set(frame)
            for chain, kind in kinds.items():
                for name in chain:
                    if name not in reader.weighted:
                        continue
                    angle = math.degrees(sprung[name].angle(plain[name], 0.0))
                    stats[kind]["bone_frames"] += 1
                    stats[kind]["over"] += angle > OVER_LIMIT
                    if angle > stats[kind]["swing"]:
                        stats[kind]["swing"] = angle
                        stats[kind]["swing_at"] = (name, frame)
        for chain, kind in kinds.items():
            shown = [name for name in chain if name in reader.weighted]
            if not shown:
                continue
            direction = sprung[shown[-1]]   # the last bone that moves mesh
            if chain in last_tip:
                angle = math.degrees(direction.angle(last_tip[chain], 0.0)) * fps / 60.0 / step
                stats[kind]["flicker"].append(angle)
                per = stats[kind].setdefault("per_chain", {}).setdefault(shown[-1], [])
                per.append(angle)
            last_tip[chain] = direction
    out = {}
    for kind, s in stats.items():
        inside, bare, flick = s["inside"], s["skin"], sorted(s["flicker"])
        out[kind] = {"chains": sum(1 for k in kinds.values() if k == kind),
                     # inside the body and clothes / the bare skin; at rest (first frame) vs the most while moving
                     "inside_rest": inside[0] if inside else 0, "inside_max": max(inside) if inside else 0,
                     "skin_rest": bare[0] if bare else 0, "skin_max": max(bare) if bare else 0,
                     "inside_mean": round(sum(inside) / len(inside), 1) if inside else 0,
                     # newly inside (not inside at rest): the most in one frame, the mean, and where (point-frames)
                     "new_max": max(s["new"]) if s["new"] else 0,
                     "new_mean": round(sum(s["new"]) / len(s["new"]), 1) if s["new"] else 0,
                     "new_skin_max": max(s["new_skin"]) if s["new_skin"] else 0,
                     "depth_cm": [round(100 * sorted(s["depths"])[int(q * (len(s["depths"]) - 1))], 1)
                                  for q in (0.5, 0.9, 0.99)] if s.get("depths") else [],
                     "regions": dict(sorted(s["regions"].items(), key=lambda kv: -kv[1])[:6]),
                     "swing_max": round(s["swing"], 1), "swing_at": s.get("swing_at"),
                     # share of bone-frames turned further than the solver's limit from where the motion puts them
                     "over_limit": round(s["over"] / max(s["bone_frames"], 1), 4),
                     "flicker_p99": round(flick[int(0.99 * (len(flick) - 1))], 2) if flick else 0.0,
                     "flicker_max": round(flick[-1], 2) if flick else 0.0,
                     # the chains that flicker most: last mesh bone -> p90 of its tip's turn per 1/60 s
                     "worst": dict(sorted(((name, round(sorted(v)[int(0.9 * (len(v) - 1))], 1))
                                           for name, v in s.get("per_chain", {}).items()), key=lambda kv: -kv[1])[:5])}
    return out
