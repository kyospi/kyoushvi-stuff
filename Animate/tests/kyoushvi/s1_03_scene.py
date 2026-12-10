# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-03 test scene and dummy bake, shared by s1_03_jobs_blender.py (background) and s1_03_jobs_windowed.py.

Import it after the add-on is enabled (it uses setup_wizard.kyoushvi). Not a test of its own.

The scene: rig Hero (root, spine, head, tail, grab, reach) keyed over FRAMES frames, with grab copying a vertex group
of Handle (a Geometry Nodes mesh whose node input and node tree read Feeder and Feeder2), reach in IK on Goal (an
empty parented to the moving mesh Anchor) and spine driven by the shape key of Dial. Heavy meshes that change every
frame (HeroBody on Hero, BuddyBody on the second rig Buddy) and a heavy Prop, hair curves, a text, a collection
instance (Crowd), Shy (hidden with H), AlreadyHidden (disabled in viewports) and LinkedThing (linked from a library).
"""
import hashlib
import os
import time

import bpy
import numpy as np

from setup_wizard.kyoushvi import bake, jobs, keyops

FRAMES = 1800
REST_FRAME = (37, 0.25)   # the frame the tests leave the scene on (a subframe, so restoring it is checked too)
NEEDED = {"Hero", "Handle", "Feeder", "Feeder2", "Goal", "Anchor", "Dial"}
KEPT = {"Handle", "Feeder", "Feeder2", "Anchor", "Dial"}
HIDDEN = {"HeroBody", "BuddyBody", "Prop", "HeroHair", "Title", "Crowd", "Shy"}


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def grid(name, size, levels=0):
    """A size x size vertex grid; with a Subdivision modifier it is expensive to evaluate. A Smooth modifier goes
    after it: with a Subdivision last, Blender leaves the subdivision to the GPU at draw time (preference GPU
    Subdivision), and in background mode it would cost nothing."""
    import bmesh
    mesh = bpy.data.meshes.new(name + "Mesh")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=size, y_segments=size, size=0.5)
    bm.to_mesh(mesh)
    bm.free()
    obj = link(bpy.data.objects.new(name, mesh))
    if levels:
        modifier = obj.modifiers.new("Subdivision", "SUBSURF")
        modifier.levels = levels
        smooth = obj.modifiers.new("Smooth", "SMOOTH")
        smooth.factor, smooth.iterations = 0.1, 1
    return obj


def make_rig(name, bones):
    data = bpy.data.armatures.new(name + "Data")
    rig = link(bpy.data.objects.new(name, data))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for number, (bone_name, parent) in enumerate(bones):
        bone = data.edit_bones.new(bone_name)
        bone.head = (number * 0.1, 0.0, 0.0)
        bone.tail = (number * 0.1, 0.0, 0.2)
        if parent:
            bone.parent = data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def skin(mesh_obj, rig, bone):
    group = mesh_obj.vertex_groups.new(name=bone)
    group.add(range(len(mesh_obj.data.vertices)), 1.0, "REPLACE")
    modifier = mesh_obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = rig
    mesh_obj.modifiers.move(len(mesh_obj.modifiers) - 1, 0)


def key_frames(owner, path, values, index=-1):
    for frame, value in values:
        if index >= 0:
            getattr(owner, path)[index] = value
        else:
            setattr(owner, path, value)
        owner.keyframe_insert(path, index=index, frame=frame)


def node_tree(feeder2):
    tree = bpy.data.node_groups.new("HandleNodes", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    extra = tree.interface.new_socket("Extra", in_out="INPUT", socket_type="NodeSocketObject")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = tree.nodes, tree.links
    group_in, group_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    by_socket, by_node = nodes.new("GeometryNodeObjectInfo"), nodes.new("GeometryNodeObjectInfo")
    by_node.inputs["Object"].default_value = feeder2
    join = nodes.new("GeometryNodeJoinGeometry")
    links.new(group_in.outputs["Extra"], by_socket.inputs["Object"])
    links.new(group_in.outputs["Geometry"], join.inputs["Geometry"])
    links.new(by_socket.outputs["Geometry"], join.inputs["Geometry"])
    links.new(by_node.outputs["Geometry"], join.inputs["Geometry"])
    links.new(join.outputs["Geometry"], group_out.inputs["Geometry"])
    return tree, extra.identifier


def build(folder):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps, scene.render.fps_base = 1, FRAMES, 30, 1.0
    hero = make_rig("Hero", [("root", None), ("spine", "root"), ("head", "spine"), ("tail", "root"),
                             ("grab", "root"), ("reach", "spine")])
    buddy = make_rig("Buddy", [("root", None), ("spine", "root")])
    pb = hero.pose.bones
    key_frames(pb["root"], "location", [(1, (0, 0, 0)), (700, (0.4, 0.1, 0)), (1300, (0.1, 0.5, 0.2)),
                                        (FRAMES, (0, 0, 0.3))])
    pb["head"].rotation_mode = "XYZ"
    key_frames(pb["head"], "rotation_euler", [(1, (0, 0, 0)), (500, (0.4, 0.2, 0)), (1100, (-0.3, 0, 0.5)),
                                              (FRAMES, (0, 0.1, 0))])
    key_frames(buddy.pose.bones["spine"], "rotation_quaternion", [(1, (1, 0, 0, 0)), (FRAMES, (0.9, 0.3, 0, 0))])

    body = grid("HeroBody", 60, levels=2)
    skin(body, hero, "spine")
    body.shape_key_add(name="Basis")
    body.shape_key_add(name="Smile").value = 0.3
    buddy_body = grid("BuddyBody", 60, levels=2)
    skin(buddy_body, buddy, "spine")
    grid("Prop", 60, levels=2)

    # grab: Copy Location to a vertex group of Handle, a Geometry Nodes mesh whose tree reads two more objects
    handle = grid("Handle", 2)
    grip = handle.vertex_groups.new(name="grip")
    grip.add([0, 1], 1.0, "REPLACE")
    key_frames(handle, "location", [(1, (1, 0, 0)), (900, (1.5, 0.5, 0.2)), (FRAMES, (0.5, -0.4, 0.6))])
    feeder, feeder2 = grid("Feeder", 2), grid("Feeder2", 2)
    feeder.location = feeder2.location = (3, 3, 0)
    tree, socket = node_tree(feeder2)
    nodes = handle.modifiers.new("Nodes", "NODES")
    nodes.node_group = tree
    getattr(nodes.properties.inputs, socket).value = feeder   # Blender 5: modifier inputs live here
    constraint = pb["grab"].constraints.new("COPY_LOCATION")
    constraint.target, constraint.subtarget = handle, "grip"

    # reach: IK to an empty parented to a moving mesh
    anchor = grid("Anchor", 2)
    key_frames(anchor, "location", [(1, (0, 1, 0)), (FRAMES, (0.6, 1.2, 0.8))])
    goal = link(bpy.data.objects.new("Goal", None))
    goal.parent, goal.location = anchor, (0.1, 0, 0.3)
    ik = pb["reach"].constraints.new("IK")
    ik.target, ik.chain_count = goal, 1

    # spine: a driver reading the shape key of another mesh (the driver points at the Key, not the object)
    dial = grid("Dial", 2)
    dial.shape_key_add(name="Basis")
    opening = dial.shape_key_add(name="Open")
    key_frames(opening, "value", [(1, 0.0), (FRAMES, 1.0)])
    driver = pb["spine"].driver_add("location", 0).driver
    variable = driver.variables.new()
    variable.type = "SINGLE_PROP"
    variable.targets[0].id_type = "KEY"
    variable.targets[0].id = dial.data.shape_keys
    variable.targets[0].data_path = 'key_blocks["Open"].value'
    driver.expression = variable.name + " * 0.5"

    hair = link(bpy.data.objects.new("HeroHair", bpy.data.hair_curves.new("HeroHairData")))
    hair.parent = hero
    link(bpy.data.objects.new("Title", bpy.data.curves.new("TitleData", type="FONT")))
    crowd_set = bpy.data.collections.new("CrowdSet")
    crowd_set.objects.link(bpy.data.objects.new("CrowdGuy", grid("CrowdTmp", 30, levels=1).data))
    bpy.data.objects.remove(bpy.data.objects["CrowdTmp"], do_unlink=True)
    crowd = link(bpy.data.objects.new("Crowd", None))
    crowd.instance_type, crowd.instance_collection = "COLLECTION", crowd_set
    grid("AlreadyHidden", 20, levels=1).hide_viewport = True
    grid("Shy", 20, levels=1).hide_set(True)

    # a mesh linked from a library: its visibility cannot be changed
    source = bpy.data.objects.new("LinkedThing", bpy.data.meshes.new("LinkedThingMesh"))
    library_path = os.path.join(folder, "library.blend")
    bpy.data.libraries.write(library_path, {source}, fake_user=True)
    bpy.data.objects.remove(source, do_unlink=True)
    with bpy.data.libraries.load(library_path, link=True) as (_found, loaded):
        loaded.objects = ["LinkedThing"]
    link(loaded.objects[0])
    for name in ("HeroBody", "Prop", "Handle"):   # a selection the stepping must not lose (Blender deselects a
        bpy.data.objects[name].select_set(True)    # mesh disabled in viewports)
    bpy.context.view_layer.objects.active = bpy.data.objects["HeroBody"]
    scene.frame_set(1)
    bpy.context.view_layer.update()
    return hero


def evaluated_hash(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    evaluated.to_mesh_clear()
    return len(coords), hashlib.sha1(np.round(coords, 5).tobytes()).hexdigest()


def scene_state(skip_curves=None, skip_bones=()):
    """Every foreign fact a bake could change, hashed: visibility, H, selection, active object, modifiers, shape keys
    and their keys, frame, transforms, pose, all F-curves, data counts and the evaluated meshes. skip_curves:
    callable(data_path) of Hero curves the job may write; skip_bones: Hero bones whose pose those curves move."""
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rows = [("frame", scene.frame_current, round(scene.frame_subframe, 6)),
            ("active", layer.objects.active.name if layer.objects.active else None),
            ("counts", len(bpy.data.objects), len(bpy.data.actions), len(bpy.data.meshes), len(bpy.data.collections))]
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        in_layer = obj.name in layer.objects
        row = [obj.name, obj.hide_viewport, obj.hide_get() if in_layer else None, obj.hide_render,
               obj.select_get() if in_layer else None,
               tuple(round(v, 5) for column in obj.matrix_world for v in column),
               tuple((m.name, m.show_viewport) for m in obj.modifiers)]
        keys = getattr(obj.data, "shape_keys", None) if obj.data is not None else None
        if keys is not None:
            row.append(tuple((b.name, b.mute, round(b.value, 6)) for b in keys.key_blocks))
            row.append(keyops.fingerprint(keys) if keys.animation_data else None)
        if obj.animation_data is not None:
            paths = None
            if obj.name == "Hero" and skip_curves is not None:
                paths = lambda path: not skip_curves(path)  # noqa: E731
            row.append(keyops.fingerprint(obj, paths=paths))
            row.append(tuple(sorted(keyops.features(obj))) if skip_curves is None else None)
        if obj.type == "ARMATURE":
            bones = [b for b in obj.pose.bones if not (obj.name == "Hero" and b.name in skip_bones)]
            row.append(tuple(round(v, 5) for bone in bones for column in bone.matrix for v in column))
        if obj.type == "MESH" and in_layer and not obj.hide_viewport and not obj.hide_get():
            row.append(evaluated_hash(obj, depsgraph))
        rows.append(tuple(row))
    return hashlib.sha1(repr(rows).encode()).hexdigest()


def visibility():
    return {obj.name: (obj.hide_viewport, obj.hide_get() if obj.name in bpy.context.view_layer.objects else None)
            for obj in bpy.data.objects}


def tail_curves(path):
    return path.startswith('pose.bones["tail"]')


class Dummy:
    """An 1800-frame bake that samples Hero's head and writes it onto the tail bone at the end."""

    def __init__(self, frames=range(1, FRAMES + 1), cancel_at=None, fail_at=None, early_key_at=None, guard=False,
                 cost=0.001):
        self.hero, self.scene = bpy.data.objects["Hero"], bpy.context.scene   # of the file open now
        self.frames, self.cost = list(frames), cost
        self.cancel_at, self.fail_at, self.early_key_at = cancel_at, fail_at, early_key_at
        self.commits, self.hidden_seen = 0, None
        self.job = jobs.Job("Dummy Bake", self.steps(), commit=self.commit, total=len(self.frames),
                            guard=[self.hero] if guard else ())

    def read(self, frame):
        if frame == self.cancel_at:
            jobs.cancel("test")
        if frame == self.fail_at:
            raise ValueError("dummy bake broke at frame %d" % frame)
        if frame == self.early_key_at:   # breaks the rule on purpose: a key written before the end
            keyops.write(self.hero, None, 'pose.bones["tail"].location', 2, [10.0], [0.75])
        busy_until = time.perf_counter() + self.cost   # the solver's work on this frame (a spring takes 10-30 ms)
        while time.perf_counter() < busy_until:
            pass
        return tuple(self.hero.pose.bones["head"].matrix.to_quaternion())

    def steps(self):
        with bake.stepping(self.scene, [self.hero]) as state:
            self.hidden_seen = [obj.name for obj in state.hidden]
            samples = yield from bake.sample(self.scene, self.frames, self.read)
        return samples

    def commit(self, _context, samples):
        self.commits += 1
        with keyops.Writer(self.hero, "dummy", replace=True) as keys:
            keys.bone(self.hero.pose.bones["tail"], "rotation_quaternion", list(zip(self.frames, samples)))
        return len(samples)


def clear_dummy():
    """Take the dummy bake's keys out again. Removing a curve leaves the bone where the curve last put it, so the
    tail goes back to rest by hand (as the bake found it)."""
    hero = bpy.data.objects["Hero"]
    keyops.clear_owned(hero, "dummy")
    hero.pose.bones["tail"].rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    bpy.context.scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
