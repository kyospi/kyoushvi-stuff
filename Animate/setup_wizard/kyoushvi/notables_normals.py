# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables shades the character's meshes with the file's normals (X-29). Mesh work by the author of the Tangtang
file NoTables shared.

The Tangtang file's meshes hold the game's vertex buffer: apart at UV seams and sharp edges, without custom normals, so
Goo shades them with Blender's own normals of that split mesh. Only the face, which the file's author edited, has custom
normals, and the body is welded back together. The FBX setup joins the vertices and keeps the FBX's custom normals
(4 to 5 degrees off the file's on the hair and fur). Apply puts a modifier before the outline: Split Edges where the
file's mesh is apart (X-28's edge mark), then the custom normals dropped. The mesh data is never changed.
Measured on Tangtang (8 Dec 2026, face camera): hair 3.36 to 1.62, cloth 5.06 to 4.31, character 2.15 to 1.76.
Spec: docs/kyoushvi/specs/X-29.md.
"""
import bpy

from setup_wizard.kyoushvi import notables_outline
from setup_wizard.kyoushvi import notables_shader as notables

MODIFIER = "NT File Normals"
GROUP = "NT File Normals"
TAG = "ky_notables_normals"     # on the group Apply made
SPLIT_INPUT = "Split"


def wanted(keys, normals):
    """{mesh key: split} for the character's mesh keys that take the file's normals. `normals` is _read_scene's
    {"custom", "weld"} per file mesh key. A key the file has without custom normals: split unless the file welds that
    mesh. A key the file does not have: split, on the file's own character only (a key in common; the file's author
    joined such meshes into others, cloth_03 into cloth_02). Another character keeps its normals."""
    keys = [key for key in keys if key is not None]
    if not any(key in normals for key in keys):
        return {}
    plan = {}
    for key in keys:
        found = normals.get(key)
        if found is None:
            plan[key] = True
        elif not found["custom"]:
            plan[key] = not found["weld"]
    return plan


def split_input(modifier):
    """The identifier of the group's Split input on `modifier`."""
    return next(item.identifier for item in modifier.node_group.interface.items_tree
                if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == SPLIT_INPUT)


def _group():
    """The group Apply puts on the meshes (made once): the mesh apart at X-28's edge mark when Split is on, then
    without custom normals."""
    group = next((g for g in bpy.data.node_groups if g.get(TAG) and g.library is None), None)
    if group is not None:
        return group
    group = bpy.data.node_groups.new(GROUP, "GeometryNodeTree")
    group[TAG] = True
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    face.new_socket(SPLIT_INPUT, in_out="INPUT", socket_type="NodeSocketBool")
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = group.nodes, group.links
    given, out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    marked = nodes.new("GeometryNodeInputNamedAttribute")
    marked.data_type = "BOOLEAN"
    marked.inputs["Name"].default_value = notables_outline.SPLIT
    both = nodes.new("FunctionNodeBooleanMath")
    both.operation = "AND"
    split = nodes.new("GeometryNodeSplitEdges")
    plain = nodes.new("GeometryNodeRemoveAttribute")
    plain.inputs["Name"].default_value = "custom_normal"
    for node, x, y in ((given, -600, 0), (marked, -600, -200), (both, -400, -150), (split, -200, 0), (plain, 0, 0),
                       (out, 200, 0)):
        node.location = x, y
    links.new(marked.outputs["Attribute"], both.inputs[0])
    links.new(given.outputs[SPLIT_INPUT], both.inputs[1])
    links.new(given.outputs[0], split.inputs["Mesh"])
    links.new(both.outputs[0], split.inputs["Selection"])
    links.new(split.outputs["Mesh"], plain.inputs["Geometry"])
    links.new(plain.outputs["Geometry"], out.inputs[0])
    return group


def _ours(obj):
    return [m for m in obj.modifiers if m.type == "NODES" and m.node_group is not None and m.node_group.get(TAG)]


def _before_outline(obj, modifier):
    """`modifier` (the last one) moved right before the mesh's first outline or NoTables' dirt modifier."""
    from setup_wizard.kyoushvi import performance_mode as pm
    index = next((i for i, m in enumerate(obj.modifiers)
                  if m != modifier and (pm.is_outline_modifier(m) or m.name == notables.DIRT_MODIFIER)), None)
    if index is not None:
        obj.modifiers.move(len(obj.modifiers) - 1, index)


def apply(scene, rig, found):
    """The file's normals on the character's meshes `wanted` picks. `found` is notables_shader._read_scene(path).
    Returns how many meshes take them."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.utils.modifier_utils import set_modifier_property
    meshes = pm.character_meshes(scene, [rig])
    plan = wanted([notables._mesh_key(obj.name) for obj in meshes], found.get("normals") or {})
    done = 0
    for obj in meshes:
        split = plan.get(notables._mesh_key(obj.name))
        if split is None:
            continue
        if split:
            notables_outline._mark(obj.data)
        present = _ours(obj)
        modifier = present[0] if present else obj.modifiers.new(MODIFIER, "NODES")
        if not present:
            modifier.node_group = _group()
            _before_outline(obj, modifier)
        set_modifier_property(modifier, split_input(modifier), split)
        done += 1
    return done


def remove(scene, rig):
    """The modifiers Apply put on the character's meshes gone (found by their group, renamed or not), the split marks
    off, the group removed once nothing uses it."""
    from setup_wizard.kyoushvi import performance_mode as pm
    for obj in pm.character_meshes(scene, [rig]):
        for modifier in _ours(obj):
            obj.modifiers.remove(modifier)
        notables_outline._unmark(obj.data)
    groups = [g for g in bpy.data.node_groups if g.get(TAG) and g.library is None]
    users = bpy.data.user_map(subset=groups) if groups else {}
    for group in groups:
        if not users[group]:
            bpy.data.node_groups.remove(group)
