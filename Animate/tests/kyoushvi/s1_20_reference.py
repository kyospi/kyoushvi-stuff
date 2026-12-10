# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The spring bake as it was before S1-20, kept as the reference the one-pass bake is compared with (ROADMAP-10 S1-20:
"keys identical"). Not a test itself: s1_20_spring_one_pass_blender.py imports it inside Blender.

These are the pre-S1-20 functions of setup_wizard/kyoushvi/sway_spring.py (kyoushvi/main at ea65f14), unchanged
except for imports: one bake per part, a Python loop over every vertex weight for each collider, scene.frame_set on
every frame with the meshes as they are, keys deleted first and written unowned. Helpers that S1-20 did not change
(HeadShell, _pairs, _shell_needs, _torso_needs, swing_limits) are used from the add-on. Q-10 replaced the solver and
Q-11 the collisions: the per-frame presets and the helpers it removed from the add-on (_push_out, _keep_off_face,
_smoothed, _UP, _GRAVITY) are kept here as they were (kyoushvi/main at 20bb034), so this stays the old bake: the S1-20
test uses it to write spring keys "the old way" (an older file) and checks that Update and Clear handle them.
make_spring() is what the Make Spring button did.
"""
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import physics_bones
from setup_wizard.kyoushvi import sway_spring as ss
from setup_wizard.kyoushvi.anim_utils import action_fcurves, write_rotation_keys


_UP = Vector((0.0, 1.0, 0.0))
_GRAVITY = Vector((0.0, 0.0, -1.0))
OLD_PRESETS = {  # stiffness, damping, gravity (share of the bone length per frame)
    "HAIR": (0.14, 0.26, 0.010),
    "CLOTH": (0.09, 0.36, 0.012),
    "SOFT": (0.05, 0.18, 0.008),
    "STIFF": (0.32, 0.45, 0.00),
    # B-24: the hair's default. Kyoushvi found the hair "terlalu liar" on Soft (meant for skirts). Measured on her
    # dance (Elyms, 131 hair bones): a strand's tip strays from the head's motion by a median 3.6 degrees (p99 20)
    # against Soft 9.2 (p99 45) and Hair 13 (p99 63). Damping calms it most; less damping only whips the chain.
    "CALM": (0.50, 0.65, 0.006),
}


def _push_out(tip, colliders, capsules):
    for name, radius in colliders:
        head, tail = capsules[name]
        distance, closest = ss._segment_distance(tip, head, tail)
        if distance < radius:
            away = tip - closest
            tip = closest + (away.normalized() if away.length > 1e-9 else Vector((0.0, -1.0, 0.0))) * radius
    return tip


def _keep_off_face(base, moved, length, keep, shell, to_head, from_head):
    """The bone's tip moved so that its tip, its middle and its mesh points stay off the face (bone length kept).
    base: the bone's rest frame at its parent's current pose (its head is base.translation)."""
    head = base.translation
    to_bone = base.to_3x3().inverted()
    for _step in range(4):
        tip = to_head @ moved
        middle = to_head @ ((head + moved) / 2.0)
        shift = (shell.push(tip, keep[0]) - tip) + (shell.push(middle, keep[1]) - middle) * 2.0
        if keep[2]:
            turn = _UP.rotation_difference((to_bone @ (moved - head)).normalized())
            deepest = Vector()
            for offset, need in keep[2]:
                point = to_head @ (base @ (turn @ offset))
                push = shell.push(point, need) - point
                if push.length > 1e-7:
                    # a point nearer the pivot moves less when the bone turns: move the tip further (at most 2x)
                    lever = length / max((turn @ offset).length, length * 0.5)
                    if push.length * lever > deepest.length:
                        deepest = push * lever
            shift += deepest
        if shift.length < 1e-6:
            break
        moved = moved + from_head @ shift
        direction = moved - head
        if direction.length < 1e-9:
            break
        moved = head + direction.normalized() * length
    return moved


def _smoothed(samples):
    """A light 1-2-1 filter over the frames (B-24, "rambut masih agak sedikit jittery"): takes out shakes of 2-3
    frames (a strand resting on the face or chest flickering in and out of contact, the surface seen past a curve
    jumping) and keeps a sway of 8 frames at 85 %. The first and last frames stay as they are."""
    if len(samples) < 3:
        return samples
    out = [samples[0]]
    for (_before, a), (frame, b), (_after, c) in zip(samples, samples[1:], samples[2:]):
        out.append((frame, Quaternion((a.w + 2 * b.w + c.w, a.x + 2 * b.x + c.x, a.y + 2 * b.y + c.y,
                                       a.z + 2 * b.z + c.z)).normalized()))
    out.append(samples[-1])
    return out



def body_colliders(scene, rig):
    names = [bone.name for bone in rig.data.bones if ss._BODY_BONES.search(bone.name)]
    if not names:
        return []
    to_rig = rig.matrix_world.inverted()
    points = []
    for obj in pm.character_meshes(scene, [rig]):
        mesh = obj.data
        co = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        matrix = np.array(to_rig @ obj.matrix_world)
        points.append(co @ matrix[:3, :3].T + matrix[:3, 3])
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
        found.append((name, float(np.percentile(distances[mine, index], ss._SKIN_SHARE))))
    return found


def head_shell(scene, rig, strands):
    meshes = [obj for obj in pm.character_meshes(scene, [rig]) if obj.data.polygons]
    candidates = {name for obj in meshes for name in obj.vertex_groups.keys() if name in rig.data.bones
                  and (name in ss._HEAD_BONES or (ss._HEAD_NAME.search(name) and not ss._NOT_HEAD.search(name)))}
    if not candidates:
        return None
    weighed = []
    counts = dict.fromkeys(candidates, 0)
    for obj in meshes:
        names = {group.index: group.name for group in obj.vertex_groups}
        count = len(obj.data.vertices)
        strand = np.zeros(count)
        heads = {name: np.zeros(count) for name in candidates if name in obj.vertex_groups}
        for vertex in obj.data.vertices:
            for entry in vertex.groups:
                name = names[entry.group]
                if name in heads:
                    heads[name][vertex.index] = entry.weight
                elif name in strands and entry.weight > strand[vertex.index]:
                    strand[vertex.index] = entry.weight
        for name, weights in heads.items():
            counts[name] += int((weights >= 0.5).sum())
        weighed.append((obj, strand, heads))
    head = max(counts, key=counts.get)
    if counts[head] < 50:
        return None
    bone = rig.data.bones[head]
    to_head = bone.matrix_local.inverted() @ rig.matrix_world.inverted()
    pieces = []
    for obj, strand, heads in weighed:
        mesh = obj.data
        weights = heads.get(head)
        skin = {index for index, material in enumerate(mesh.materials)
                if material is not None and ss._FACE_MATERIAL.search(material.name)}
        if weights is None or (not skin and mesh.shape_keys is None):
            continue
        free = strand <= 0.3
        if skin:
            kept = [polygon.vertices[:] for polygon in mesh.polygons
                    if polygon.material_index in skin and all(free[i] for i in polygon.vertices)]
        else:
            kept = [polygon.vertices[:] for polygon in mesh.polygons
                    if all(free[i] and weights[i] >= 0.5 for i in polygon.vertices)]
        if not kept:
            continue
        co = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", co)
        matrix = np.array(to_head @ obj.matrix_world)
        pieces.append((co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3], weights, kept))
    on_head = []
    for co, weights, kept in pieces:
        used = np.zeros(len(co), dtype=bool)
        used[np.concatenate([np.array(polygon) for polygon in kept])] = True
        on_head.append(co[used & (weights >= 0.5)])
    on_head = np.concatenate(on_head) if on_head else np.empty((0, 3))
    if len(on_head) < 50:
        return None
    centre = (on_head.min(axis=0) + on_head.max(axis=0)) / 2.0
    reach = float(np.linalg.norm(on_head - centre, axis=1).max()) * 1.1
    vertices, polygons = [], []
    for co, _weights, kept in pieces:
        near = np.linalg.norm(co - centre, axis=1) <= reach
        offset = len(vertices)
        vertices.extend(Vector(point) for point in co.tolist())
        polygons.extend([offset + index for index in polygon] for polygon in kept if all(near[i] for i in polygon))
    if not polygons:
        return None
    return ss.HeadShell(head, BVHTree.FromPolygons(vertices, polygons), Vector(centre.tolist()), reach)


def torso_shell(scene, rig, strands):
    holder = next((name for name in ss._TORSO_HOLDERS if name in rig.data.bones), None)
    torso_bones = {name for name in rig.data.bones.keys() if ss._TORSO_BONES.search(name)}
    if holder is None or not torso_bones:
        return None
    to_holder = rig.data.bones[holder].matrix_local.inverted() @ rig.matrix_world.inverted()
    vertices, polygons, used = [], [], []
    for obj in pm.character_meshes(scene, [rig]):
        mesh = obj.data
        if not mesh.polygons:
            continue
        names = {group.index: group.name for group in obj.vertex_groups}
        count = len(mesh.vertices)
        torso, strand = np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
        for vertex in mesh.vertices:
            for entry in vertex.groups:
                name = names.get(entry.group)
                if name in torso_bones and entry.weight >= 0.5:
                    torso[vertex.index] = True
                elif name in strands and entry.weight > 0.3:
                    strand[vertex.index] = True
        kept = torso & ~strand
        if not kept.any():
            continue
        co = np.empty(count * 3)
        mesh.vertices.foreach_get("co", co)
        matrix = np.array(to_holder @ obj.matrix_world)
        co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        offset = len(vertices)
        vertices.extend(Vector(point) for point in co.tolist())
        polygons.extend([offset + index for index in polygon.vertices] for polygon in mesh.polygons
                        if all(kept[index] for index in polygon.vertices))
        used.append(co[kept])
    if not polygons:
        return None
    used = np.concatenate(used)
    centre = (used.min(axis=0) + used.max(axis=0)) / 2.0
    reach = float(np.linalg.norm(used - centre, axis=1).max()) * 1.05
    return ss.HeadShell(holder, BVHTree.FromPolygons(vertices, polygons), Vector(centre.tolist()), reach)


def strand_vertices(scene, rig, found):
    bones = {bone.name for chain in found for bone in chain}
    owned = {name: [] for name in bones}
    for obj in pm.character_meshes(scene, [rig]):
        groups = {g.index: g.name for g in obj.vertex_groups if g.name in bones}
        if not groups:
            continue
        to_rig = rig.matrix_world.inverted() @ obj.matrix_world
        for vertex in obj.data.vertices:
            for entry in vertex.groups:
                name = groups.get(entry.group)
                if name is not None and entry.weight >= 0.5:
                    owned[name].append((entry.weight, to_rig @ vertex.co))
    return owned


def clear_spring(rig, target, start=None, end=None):
    paths = {ss._rotation_path(bone) for chain in ss.chains(rig, target) for bone in chain}
    removed = 0
    for curve in action_fcurves(rig):
        if curve.data_path not in paths:
            continue
        for point in reversed(list(curve.keyframe_points)):
            if (start is None or point.co.x >= start - 1e-4) and (end is None or point.co.x <= end + 1e-4):
                curve.keyframe_points.remove(point)
                removed += 1
    for chain in ss.chains(rig, target):
        for bone in chain:
            if not bone.get(ss._SWAY_TAG):
                bone.rotation_quaternion = Quaternion()
    return removed


def bake_spring(rig, scene, target, start, end, stiffness, damping, gravity, collide=False):
    physics_bones.file_unfiled(rig)
    found = ss.chains(rig, target)
    colliders = body_colliders(scene, rig) if collide else []
    pairs = ss._pairs(rig, found, colliders) if colliders else {}
    strands = {bone.name for chain in found for bone in chain}
    shell = head_shell(scene, rig, strands) if collide else None
    torso = torso_shell(scene, rig, strands) if collide else None
    vertices = strand_vertices(scene, rig, found)
    limits = ss.swing_limits(scene, rig, found, vertices)
    needs = ss._shell_needs(rig, found, shell, vertices) if shell is not None else {}
    torso_needs = ss._torso_needs(rig, found, torso) if torso is not None else {}
    used = sorted({name for mine in pairs.values() for name, _radius in mine})
    clear_spring(rig, target, start, end)
    for chain in found:
        for bone in chain:
            bone.rotation_mode = "QUATERNION"
    offsets = {bone.name: (bone.parent.bone.matrix_local.inverted() @ bone.bone.matrix_local
                           if bone.parent else bone.bone.matrix_local.copy())
               for chain in found for bone in chain}
    tips = {}
    samples = {bone.name: [] for chain in found for bone in chain}
    up, gravity_vector = _UP, _GRAVITY

    for frame in range(int(start), int(end) + 1):
        scene.frame_set(frame)
        capsules = {name: (rig.pose.bones[name].head.copy(), rig.pose.bones[name].tail.copy()) for name in used}
        if shell is not None:
            head_matrix = rig.pose.bones[shell.bone_name].matrix
            to_head, from_head = head_matrix.inverted(), head_matrix.to_3x3()
        if torso is not None:
            torso_matrix = rig.pose.bones[torso.bone_name].matrix
            to_torso, from_torso = torso_matrix.inverted(), torso_matrix.to_3x3()
        simulated = {}
        for chain in found:
            root_parent = chain[0].parent
            rigid_parent = root_parent.matrix.copy() if root_parent else None
            parent_matrix = simulated.get(root_parent.name, rigid_parent) if root_parent else None
            for bone in chain:
                base = parent_matrix @ offsets[bone.name] if parent_matrix is not None else offsets[bone.name]
                rigid_parent = rigid_parent @ offsets[bone.name] if rigid_parent is not None else offsets[bone.name]
                head = base.translation
                rigid_direction = (rigid_parent.to_3x3() @ up).normalized()
                length = bone.bone.length
                rigid_tip = head + rigid_direction * length
                position, previous = tips.get(bone.name, (rigid_tip, rigid_tip))
                velocity = (position - previous) * (1.0 - damping)
                moved = position + velocity + (rigid_tip - position) * stiffness + gravity_vector * (gravity * length)
                direction = (moved - head)
                direction = direction.normalized() if direction.length > 1e-9 else rigid_direction
                limit = limits[bone.name]
                if rigid_direction.angle(direction) > limit:
                    axis = rigid_direction.cross(direction)
                    direction = Quaternion(axis.normalized(), limit) @ rigid_direction
                moved = head + direction * length
                free = moved
                for _step in range(2):
                    if not pairs.get(bone.name):
                        break
                    pushed = _push_out(moved, pairs[bone.name], capsules)
                    if (pushed - moved).length < 1e-6:
                        break
                    direction = (pushed - head).normalized() if (pushed - head).length > 1e-9 else direction
                    moved = head + direction * length
                if bone.name in needs:
                    moved = _keep_off_face(base, moved, length, needs[bone.name], shell, to_head, from_head)
                    direction = (moved - head).normalized()
                if bone.name in torso_needs:
                    moved = _keep_off_face(base, moved, length, torso_needs[bone.name], torso, to_torso,
                                              from_torso)
                    direction = (moved - head).normalized()
                push = moved - free
                speed = free - position
                if push.length > 1e-7:
                    normal = push.normalized()
                    into = speed.dot(normal)
                    if into < 0.0:
                        speed = speed - normal * into
                tips[bone.name] = (moved, moved - speed)
                local = base.to_3x3().inverted() @ direction
                rotation = up.rotation_difference(local.normalized())
                samples[bone.name].append((frame, rotation))
                parent_matrix = base @ rotation.to_matrix().to_4x4()
                simulated[bone.name] = parent_matrix

    for chain in found:
        for bone in chain:
            previous = None
            for frame, rotation in samples[bone.name]:
                if previous is not None and previous.dot(rotation) < 0.0:
                    rotation.negate()
                previous = rotation.copy()
            write_rotation_keys(bone, _smoothed(samples[bone.name]))
    scene.frame_set(int(start))
    return len(samples)


def make_spring(scene, rig):
    """What the Make Spring button did before S1-20: one bake per part, each with its Feel, over the scene range."""
    target = scene.ky_motion_target
    ss.remove_sway(rig, target)
    ss._switch_on(scene, target)
    count = 0
    for part in ss.target_parts(target):
        if ss.chains(rig, part):
            count += bake_spring(rig, scene, part, scene.frame_start, scene.frame_end,
                                 *OLD_PRESETS[ss.preset_for(scene, part)], collide=scene.ky_spring_collide)
    return count
