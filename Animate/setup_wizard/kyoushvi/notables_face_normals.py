# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables shades the character's face with the file face's own normals (X-32). Face work by the author of the
Tangtang file NoTables shared.

The Tangtang file's author edited the face and gave it custom normals of their own (X-29: the only mesh of the file
with custom normals); the FBX setup's face keeps the FBX's. The file's face has other faces than ours (ours holds the
eye shadow, a mesh of its own in the file), so the normals cannot be copied corner by corner: Apply moves them over by
nearest face (a Data Transfer of custom normals, as Blender's modifier does it), once, in the rest pose, onto the
mesh's own custom normals. The normals the face had are kept on the mesh and come back with back to AKE. A face that
does not lie where the file's does (another character's face, one moved or scaled) keeps its normals and is named, as
does one in Edit Mode (leaving Edit Mode writes the mesh again from the edited copy) and one other objects wear too
(the normals are the mesh's: another character's face would change with it).
Measured on Tangtang (9 Dec 2026, face camera): face 2.46 to 2.16, eyes 2.07 to 1.94. Spec:
docs/kyoushvi/specs/X-32.md.
"""
import json

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from setup_wizard.kyoushvi import notables_shader as notables

STATE = "ky_notables_face_normals"      # on a mesh: {"custom": it had custom normals before Apply}
SAVED = "ky_nt_custom_normal_before"    # corner attribute: the mesh's normals before Apply
LINE_UP = 0.001                         # mesh units (metres for the game's FBX): the most a face's vertices may lie
                                        # off the file's (median)
_SKIP = {"libraries", "screens", "window_managers", "workspaces"}


def wanted(meshes, normals):
    """[(mesh object, the file's mesh name)] for the character's meshes whose key the file has with custom normals."""
    found = []
    for obj in meshes:
        spec = normals.get(notables._mesh_key(obj.name))
        if spec and spec.get("custom") and spec.get("mesh"):
            found.append((obj, spec["mesh"]))
    return found


def _corner_normals(mesh):
    values = np.empty(len(mesh.loops) * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", values)
    return values.reshape(-1, 3)


def _lines_up(mesh, source):
    """The median distance of the mesh's vertices to the file's mesh is within LINE_UP (in the mesh's own units, the
    object's scale taken as 1: both are the game's rest pose in its own space)."""
    tree = BVHTree.FromPolygons([v.co for v in source.vertices], [p.vertices for p in source.polygons])
    gaps = []
    for vertex in mesh.vertices:
        hit = tree.find_nearest(vertex.co)
        gaps.append(hit[3] if hit[0] is not None else float("inf"))
    return bool(gaps) and float(np.median(gaps)) <= LINE_UP


def _transferred(mesh, source):
    """The corner normals Blender's Data Transfer (nearest face, interpolated) gives `mesh` from `source`, both in
    the rest pose without shape keys; computed on copies in the scene the context evaluates, nothing of them stays."""
    target = mesh.copy()
    target_obj = bpy.data.objects.new("Animate face normals", target)
    source_obj = bpy.data.objects.new("Animate file face", source)
    try:
        bpy.context.scene.collection.objects.link(target_obj)
        bpy.context.scene.collection.objects.link(source_obj)
        if target.shape_keys is not None:
            target_obj.shape_key_clear()
        modifier = target_obj.modifiers.new("Animate file normals", "DATA_TRANSFER")
        modifier.object = source_obj
        modifier.use_object_transform = False   # both in their own space: the game's rest pose
        modifier.use_loop_data = True
        modifier.data_types_loops = {"CUSTOM_NORMAL"}
        modifier.loop_mapping = "POLYINTERP_NEAREST"
        graph = bpy.context.evaluated_depsgraph_get()
        graph.update()
        found = _corner_normals(target_obj.evaluated_get(graph).data)
    finally:
        bpy.data.objects.remove(target_obj)
        bpy.data.objects.remove(source_obj)
        bpy.data.meshes.remove(target)
    return found


def _kinds():
    """bpy.data's ID collections a linked mesh can bring (its materials, their images and groups, objects they name and
    those objects' data...)."""
    return [name for name in dir(bpy.data) if name not in _SKIP and not name.startswith("_")
            and isinstance(getattr(bpy.data, name, None), bpy.types.bpy_prop_collection)]


def _file_meshes(path, names):
    """Link the file's meshes `names`; returns ({name: mesh}, what to remove after: the IDs and libraries it added)."""
    before = {kind: {b.as_pointer() for b in getattr(bpy.data, kind)} for kind in _kinds()}
    libraries = {lib.as_pointer() for lib in bpy.data.libraries}
    with bpy.data.libraries.load(path, link=True) as (source, target):
        target.meshes = [name for name in names if name in source.meshes]
    got = {mesh.name: mesh for mesh in target.meshes if mesh is not None}
    return got, (before, libraries)


def _drop(added):
    """Remove what _file_meshes linked (the meshes and what they brought: materials, images...) and its Library."""
    before, libraries = added
    blocks = [b for kind, known in before.items() for b in getattr(bpy.data, kind) if b.as_pointer() not in known]
    if blocks:
        bpy.data.batch_remove(blocks)
    for library in [lib for lib in bpy.data.libraries if lib.as_pointer() not in libraries]:
        bpy.data.libraries.remove(library)


def _keep(mesh):
    """The mesh's normals before Apply, once: a corner attribute and whether they were custom."""
    if STATE in mesh:
        return
    old = mesh.attributes.get(SAVED)
    if old is not None:
        mesh.attributes.remove(old)
    saved = mesh.attributes.new(SAVED, "FLOAT_VECTOR", "CORNER")
    saved.data.foreach_set("vector", _corner_normals(mesh).ravel())
    mesh[STATE] = json.dumps({"custom": mesh.has_custom_normals})


def apply(scene, rig, path, found):
    """The file face's normals on the character's meshes the file has with custom normals. `found` is
    notables_shader._read_scene(path). Returns {"set": meshes now with the file's normals, "apart": meshes not in
    line with the file's, "editing": meshes in Edit Mode, "shared": meshes other objects wear too; all left as they
    were}."""
    from setup_wizard.kyoushvi import performance_mode as pm
    facts = {"set": 0, "apart": [], "editing": [], "shared": []}
    work = wanted(pm.character_meshes(scene, [rig]), found.get("normals") or {})
    if not work:
        return facts
    meshes, added = _file_meshes(path, sorted({name for _obj, name in work}))
    try:
        for obj, name in work:
            source = meshes.get(name)
            if source is None or not source.has_custom_normals:
                continue
            if obj.data.is_editmode:
                facts["editing"].append(obj.name)
                continue
            if not _lines_up(obj.data, source):
                facts["apart"].append(obj.name)
                continue
            if obj.data.users > 1:     # another object, maybe another character's, wears the same mesh
                facts["shared"].append(obj.name)
                continue
            normals = _transferred(obj.data, source)
            _keep(obj.data)
            obj.data.normals_split_custom_set(normals.tolist())
            facts["set"] += 1
    finally:
        _drop(added)
    return facts


def remove(scene, rig):
    """The character's meshes' own normals back. Returns the meshes whose normals could not come back (the saved
    ones deleted since Apply, or the mesh in Edit Mode)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    lost = []
    for obj in pm.character_meshes(scene, [rig]):
        mesh = obj.data
        if STATE not in mesh:
            continue
        if mesh.is_editmode:    # kept for the next back to AKE: leaving Edit Mode would undo the change
            lost.append("%s: its normals (in Edit Mode)" % obj.name)
            continue
        state = json.loads(mesh[STATE])
        saved = mesh.attributes.get(SAVED)
        if saved is None:   # a corner attribute follows the mesh's corners; only deleting it loses it
            lost.append("%s: its normals (their saved copy was deleted)" % obj.name)
        elif state.get("custom"):
            values = np.empty(len(mesh.loops) * 3, dtype=np.float32)
            saved.data.foreach_get("vector", values)
            mesh.normals_split_custom_set(values.reshape(-1, 3).tolist())
        else:
            custom = mesh.attributes.get("custom_normal")
            if custom is not None:
                mesh.attributes.remove(custom)
        if saved is not None:
            mesh.attributes.remove(mesh.attributes[SAVED])
        del mesh[STATE]
    return lost
